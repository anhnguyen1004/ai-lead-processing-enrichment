"""Orchestration (FR-12, FR-14..16): run_id, per-record status, bounded retries, logging."""

import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lead_pipeline.ai_client import AIClient, build_client
from lead_pipeline.call_guard import CallGuard
from lead_pipeline.dedupe import detect_duplicates
from lead_pipeline.enrich import CIRCUIT_OPEN, ai_input_hash, enrich_record, has_ai_input
from lead_pipeline.ids import assign_lead_ids
from lead_pipeline.ingest import IngestError, RowIssue, read_csv
from lead_pipeline.mapping import apply_mapping, map_columns
from lead_pipeline.models import (
    AIStatus,
    DuplicateStatus,
    LeadRecord,
    ProcessingStatus,
    ValidationStatus,
)
from lead_pipeline.normalize import (
    collapse_whitespace,
    normalize_company_size,
    normalize_country,
    normalize_email,
    normalize_website,
)
from lead_pipeline.output import (
    read_rows,
    restore_ai_fields,
    upsert_output,
    upsert_quarantine,
    write_review_queue,
)
from lead_pipeline.review import assess_review
from lead_pipeline.scoring import score_record
from lead_pipeline.validate import validate_record

__all__ = ["BatchResult", "ProcessingStatus", "derive_status", "process_batch", "run_pipeline"]

_TEXT_FIELDS = ("first_name", "last_name", "company_name", "job_title", "industry", "source")


@dataclass
class BatchResult:
    records: list[LeadRecord]
    quarantined: list[RowIssue] = field(default_factory=list)
    blank_rows: int = 0
    unknown_columns: list[str] = field(default_factory=list)
    ai_calls: int = 0
    circuit_open_reason: str = ""
    ai_blocked_records: int = 0


def derive_status(validation: ValidationStatus, duplicate: DuplicateStatus) -> ProcessingStatus:
    """Overall status from sub-statuses (decisions.md, FR-12)."""
    if validation == ValidationStatus.INVALID:
        return ProcessingStatus.INVALID
    if duplicate == DuplicateStatus.DUPLICATE:
        return ProcessingStatus.DUPLICATE
    if duplicate == DuplicateStatus.POSSIBLE_DUPLICATE or validation == ValidationStatus.REVIEW:
        return ProcessingStatus.REVIEW_REQUIRED
    return ProcessingStatus.PROCESSED


def _build_record(
    lead_id: str,
    source_file: str,
    row_number: int,
    canonical: dict[str, str],
    extras: dict[str, str],
    cfg: dict[str, Any],
) -> LeadRecord:
    size = normalize_company_size(canonical["company_size"], cfg["company_size_categories"])
    return LeadRecord(
        lead_id=lead_id,
        source_file=source_file,
        row_number=row_number,
        extra_fields=extras,
        **{name: collapse_whitespace(canonical[name]) for name in _TEXT_FIELDS},
        notes=canonical["notes"],
        email_original=canonical["email"],
        email_normalized=normalize_email(canonical["email"]),
        website_original=canonical["website"],
        website_normalized=normalize_website(canonical["website"]) or "",
        country_original=canonical["country"],
        country_normalized=normalize_country(canonical["country"], cfg["country_aliases"]) or "",
        company_size_original=canonical["company_size"],
        company_size_normalized=size or "UNKNOWN",
    )


def _enrich(
    rec: LeadRecord,
    guard: CallGuard | None,
    cfg: dict[str, Any],
    prior: Mapping[str, str] | None,
    retry_failed: bool,
) -> int:
    """AI enrichment for scored records only; it never changes processing status or score.

    A previous run's result is reused only when the model input is unchanged (same hash).
    A previous FAILED result is called again only with ``retry_failed`` and while the
    record has retry runs left. A retry run is counted only if the model could be tried;
    otherwise the earlier failure is kept.

    Returns:
        The number of model calls made for this record in this run.
    """
    if rec.score is None:
        rec.ai_error = "not_scored"
        return 0
    rec.ai_input_hash = ai_input_hash(rec, cfg)
    if prior is not None and prior.get("ai_input_hash") == rec.ai_input_hash:
        try:
            restore_ai_fields(rec, prior)
        except (ValueError, KeyError):
            rec.ai_status, rec.retry_count = AIStatus.SKIPPED, 0
        else:
            if rec.ai_status in (AIStatus.SUCCESS, AIStatus.UNCERTAIN):
                return 0
            if rec.ai_status == AIStatus.FAILED:
                if not (retry_failed and rec.retry_count < cfg["ai"]["max_retry_runs"]):
                    return 0
            else:
                rec.ai_status, rec.retry_count = AIStatus.SKIPPED, 0
    is_retry = rec.ai_status == AIStatus.FAILED
    if guard is None:
        if not is_retry:
            rec.ai_error = "disabled"
        return 0
    if guard.open_reason:
        if not has_ai_input(rec):
            rec.ai_error = "insufficient_input"
            return 0
        guard.blocked_records += 1
        if not is_retry:
            rec.ai_error = CIRCUIT_OPEN
        return 0
    earlier_error = rec.ai_error
    if is_retry:
        rec.retry_count += 1
    attempts_before = rec.ai_attempts
    try:
        enrich_record(rec, guard, cfg)
    except (ValueError, KeyError, TypeError) as exc:
        rec.ai_status = AIStatus.FAILED
        rec.ai_error = f"{type(exc).__name__} while enriching"
    calls = rec.ai_attempts - attempts_before
    if rec.ai_error == CIRCUIT_OPEN:
        guard.trip("auth_error")
        guard.blocked_records += 1
        if is_retry:
            rec.ai_status, rec.ai_error = AIStatus.FAILED, earlier_error
            rec.retry_count -= 1
    elif calls:
        guard.observe(rec.ai_error)
    return calls


def process_batch(
    path: Path,
    cfg: dict[str, Any],
    ai_client: AIClient | None = None,
    previous_rows: Mapping[str, Mapping[str, str]] | None = None,
    retry_failed: bool = False,
) -> BatchResult:
    """Run FR-01..FR-09 on one CSV. A bad record becomes FAILED; it never stops the batch.

    Args:
        path: Input CSV.
        cfg: Loaded config.
        ai_client: Enrichment client. Defaults to the configured provider, or none when
            AI enrichment is disabled.
        previous_rows: Output rows of earlier runs by ``lead_id``, used to reuse AI results.
        retry_failed: Call the AI again for previously FAILED results (bounded, FR-13).

    Raises:
        IngestError: File-level problems (unreadable, no header, missing required column).
    """
    ingested = read_csv(path)
    aliases = cfg["field_aliases"]
    mapping = map_columns(ingested.header, aliases, cfg["required_fields"])
    if mapping.missing_required:
        raise IngestError(
            f"{ingested.source_file}: missing required column(s) {mapping.missing_required}"
        )

    row_numbers = [n for n, _ in ingested.rows]
    client = ai_client or build_client(cfg)
    guard = None
    if client is not None:
        guard = CallGuard(
            client,
            interval_seconds=cfg["ai"]["call_interval_seconds"],
            rate_limit_trip_after=cfg["ai"]["rate_limit_trip_after"],
        )
    ids = assign_lead_ids(ingested.source_file, row_numbers)
    records: list[LeadRecord] = []
    ai_calls = 0
    for (row_number, values), lead_id in zip(ingested.rows, ids, strict=True):
        canonical, extras = apply_mapping(values, ingested.header, mapping, list(aliases))
        try:
            rec = _build_record(lead_id, ingested.source_file, row_number, canonical, extras, cfg)
            rec.validation_status, rec.validation_errors = validate_record(rec, cfg)
            if rec.validation_status == ValidationStatus.INVALID:
                # INVALID short-circuits: only the email is normalized (decisions.md)
                rec.website_normalized = rec.country_normalized = ""
                rec.company_size_normalized = ""
        except (ValueError, KeyError, TypeError) as exc:
            rec = LeadRecord(
                lead_id=lead_id, source_file=ingested.source_file, row_number=row_number
            )
            rec.processing_status = ProcessingStatus.FAILED
            rec.error_message = f"{type(exc).__name__} while preparing record"
        records.append(rec)

    duplicates = detect_duplicates(records)
    for rec in records:
        if rec.processing_status == ProcessingStatus.FAILED:
            continue
        rec.duplicate_status, rec.duplicate_of = duplicates[rec.lead_id]
        rec.processing_status = derive_status(rec.validation_status, rec.duplicate_status)
        if rec.duplicate_status == DuplicateStatus.UNIQUE:
            try:
                result = score_record(rec, cfg)
            except (ValueError, KeyError, TypeError) as exc:
                rec.processing_status = ProcessingStatus.FAILED
                rec.error_message = f"{type(exc).__name__} while scoring"
                continue
            rec.score, rec.score_band = result.score, result.band
            rec.score_completeness_pct = result.completeness_pct
            rec.missing_factors, rec.score_reasons = result.missing_factors, result.reasons
            rec.rule_version = result.rule_version
        prior = (previous_rows or {}).get(rec.lead_id)
        ai_calls += _enrich(rec, guard, cfg, prior, retry_failed)
    for rec in records:
        rec.review_status, rec.review_reasons = assess_review(rec)
    return BatchResult(
        records=records,
        quarantined=ingested.quarantined,
        blank_rows=ingested.blank_rows,
        unknown_columns=mapping.unknown_columns,
        ai_calls=ai_calls,
        circuit_open_reason=guard.open_reason if guard else "",
        ai_blocked_records=guard.blocked_records if guard else 0,
    )


def run_pipeline(
    path: Path,
    cfg: dict[str, Any],
    output_dir: Path,
    ai_client: AIClient | None = None,
    retry_failed: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Process one CSV and upsert the results into ``output_dir`` (FR-11, FR-13).

    Writes ``processed_leads.csv`` (keyed by ``lead_id``), ``review_queue.csv``,
    ``quarantine.csv`` and ``run_summary.json``. Rerunning is safe: rows are replaced by
    ``lead_id`` and never duplicated, and the input file is only read.

    Returns:
        The run summary (also written to ``run_summary.json``).

    Raises:
        IngestError: File-level problems; nothing is written in that case.
    """
    processed_at = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    output_path = output_dir / Path(cfg["io"]["output_path"]).name
    previous = {key[0]: row for key, row in read_rows(output_path, ("lead_id",)).items()}
    batch = process_batch(path, cfg, ai_client, previous, retry_failed)
    rows, inserted, updated = upsert_output(output_path, batch.records, processed_at)
    queued = write_review_queue(output_dir / "review_queue.csv", rows)
    upsert_quarantine(output_dir / "quarantine.csv", path.name, batch.quarantined)

    batch_ids = {rec.lead_id for rec in batch.records}
    summary = {
        "processed_at": processed_at,
        "input_file": path.name,
        "rule_version": cfg["rule_version"],
        "prompt_version": cfg["prompt_version"],
        "records_in_batch": len(batch.records),
        "quarantined_rows": len(batch.quarantined),
        "blank_rows": batch.blank_rows,
        "unknown_columns": batch.unknown_columns,
        "processing_status": dict(Counter(r.processing_status for r in batch.records)),
        "review_status": dict(Counter(r.review_status for r in batch.records)),
        "ai_status": dict(Counter(r.ai_status for r in batch.records)),
        "ai_calls": batch.ai_calls,
        "circuit_breaker": {
            "open": bool(batch.circuit_open_reason),
            "reason": batch.circuit_open_reason,
            "records_blocked": batch.ai_blocked_records,
        },
        "rows_inserted": inserted,
        "rows_updated": updated,
        "rows_from_other_runs": sum(1 for row in rows if row["lead_id"] not in batch_ids),
        "total_output_rows": len(rows),
        "review_queue_rows": queued,
    }
    (output_dir / "run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
