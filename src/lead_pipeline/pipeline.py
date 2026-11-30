"""Orchestration (FR-12, FR-14..16): run_id, per-record status, bounded retries, logging."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lead_pipeline.ai_client import AIClient, build_client
from lead_pipeline.dedupe import detect_duplicates
from lead_pipeline.enrich import enrich_record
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
from lead_pipeline.scoring import score_record
from lead_pipeline.validate import validate_record

__all__ = ["BatchResult", "ProcessingStatus", "derive_status", "process_batch"]

_TEXT_FIELDS = ("first_name", "last_name", "company_name", "job_title", "industry", "source")


@dataclass
class BatchResult:
    records: list[LeadRecord]
    quarantined: list[RowIssue] = field(default_factory=list)
    blank_rows: int = 0
    unknown_columns: list[str] = field(default_factory=list)

    @property
    def ai_calls(self) -> int:
        return sum(rec.ai_attempts for rec in self.records)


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


def _enrich(rec: LeadRecord, client: AIClient | None, cfg: dict[str, Any]) -> None:
    """AI enrichment for scored records only; it never changes processing status or score."""
    if rec.score is None:
        rec.ai_error = "not_scored"
    elif client is None:
        rec.ai_error = "disabled"
    else:
        try:
            enrich_record(rec, client, cfg)
        except (ValueError, KeyError, TypeError) as exc:
            rec.ai_status = AIStatus.FAILED
            rec.ai_error = f"{type(exc).__name__} while enriching"


def process_batch(
    path: Path, cfg: dict[str, Any], ai_client: AIClient | None = None
) -> BatchResult:
    """Run FR-01..FR-09 on one CSV. A bad record becomes FAILED; it never stops the batch.

    Args:
        path: Input CSV.
        cfg: Loaded config.
        ai_client: Enrichment client. Defaults to the configured provider, or none when
            AI enrichment is disabled.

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
    ids = assign_lead_ids(ingested.source_file, row_numbers)
    records: list[LeadRecord] = []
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
        _enrich(rec, client, cfg)
    return BatchResult(
        records=records,
        quarantined=ingested.quarantined,
        blank_rows=ingested.blank_rows,
        unknown_columns=mapping.unknown_columns,
    )
