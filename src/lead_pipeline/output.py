"""FR-11/FR-13 Output: CSV files keyed by ``lead_id`` (upsert, no duplicate rows on rerun).

Files are written to a temp file and renamed, so a crash never leaves a half-written output.
Text starting with a spreadsheet formula character is prefixed with ``'`` on write and
unprefixed on read, because AI text and source fields are untrusted and the files get opened
in Excel. The original input file is never touched.
"""

import csv
import os
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from lead_pipeline.ingest import RowIssue
from lead_pipeline.models import AIStatus, LeadRecord, ReviewStatus

OUTPUT_COLUMNS = (
    "lead_id",
    "source_file",
    "row_number",
    "first_name",
    "last_name",
    "job_title",
    "email_original",
    "email_normalized",
    "company_name",
    "website_original",
    "website_normalized",
    "country_normalized",
    "company_size_normalized",
    "validation_status",
    "validation_errors",
    "duplicate_status",
    "duplicate_of",
    "score",
    "score_band",
    "score_completeness_pct",
    "score_reasons",
    "industry_category",
    "company_summary",
    "business_relevance",
    "potential_use_case",
    "ai_status",
    "ai_error",
    "ai_confidence",
    "ai_limitations",
    "ai_model",
    "ai_attempts",
    "ai_input_hash",
    "retry_count",
    "review_status",
    "review_reasons",
    "processing_status",
    "rule_version",
    "prompt_version",
    "processed_at",
    "run_id",
    "error_message",
)
REVIEW_QUEUE_COLUMNS = (
    "lead_id",
    "review_status",
    "review_reasons",
    "processing_status",
    "source_file",
    "row_number",
    "company_name",
    "email_original",
    "score",
    "score_band",
    "ai_status",
)
QUARANTINE_COLUMNS = ("source_file", "row_number", "reason")

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _escape(value: str) -> str:
    return "'" + value if value.startswith(_FORMULA_PREFIXES) else value


def _unescape(value: str) -> str:
    return value[1:] if value.startswith("'") and value[1:].startswith(_FORMULA_PREFIXES) else value


def record_to_row(record: LeadRecord, processed_at: str, run_id: str = "") -> dict[str, str]:
    """Flatten a record to the output columns; lists are joined with ``; ``."""
    values = {
        **record.model_dump(mode="json"),
        "validation_errors": "; ".join(f"{e.field}: {e.reason}" for e in record.validation_errors),
        "review_reasons": "; ".join(record.review_reasons),
        "industry_category": record.ai_industry_category,
        "company_summary": record.ai_company_summary,
        "business_relevance": record.ai_business_relevance,
        "potential_use_case": record.ai_potential_use_case,
        "prompt_version": record.ai_prompt_version,
        "processed_at": processed_at,
        "run_id": run_id,
    }
    return {
        column: _escape("" if values[column] is None else str(values[column]))
        for column in OUTPUT_COLUMNS
    }


def restore_ai_fields(record: LeadRecord, row: Mapping[str, str]) -> None:
    """Copy a previous run's AI result from an output row onto the record.

    Raises:
        ValueError: The row holds an unknown ``ai_status`` or a non-numeric count.
    """
    record.ai_status = AIStatus(row["ai_status"])
    record.ai_error = row["ai_error"]
    record.ai_confidence = row["ai_confidence"]
    record.ai_limitations = row["ai_limitations"]
    record.ai_model = row["ai_model"]
    record.ai_prompt_version = row["prompt_version"]
    record.ai_attempts = int(row["ai_attempts"] or 0)
    record.retry_count = int(row["retry_count"] or 0)
    record.ai_industry_category = row["industry_category"]
    record.ai_company_summary = row["company_summary"]
    record.ai_business_relevance = row["business_relevance"]
    record.ai_potential_use_case = row["potential_use_case"]


def read_rows(path: Path, key_columns: Sequence[str]) -> dict[tuple[str, ...], dict[str, str]]:
    """Read a CSV written by this module, keyed by ``key_columns``; empty if the file is absent."""
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        rows = [
            {name: _unescape(value or "") for name, value in row.items()}
            for row in csv.DictReader(handle)
        ]
    return {tuple(row[column] for column in key_columns): row for row in rows}


def write_rows_atomic(
    path: Path, columns: Sequence[str], rows: Iterable[Mapping[str, str]]
) -> None:
    """Write rows to ``path`` through a temp file so the old file survives any failure."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    try:
        with temp.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def upsert_output(
    path: Path, records: Sequence[LeadRecord], processed_at: str, run_id: str = ""
) -> tuple[list[dict[str, str]], int, int]:
    """Merge records into the output file by ``lead_id`` (FR-13).

    A row with the same ``lead_id`` is replaced, a new one is added and rows from other runs
    are kept, so rerunning never duplicates a lead or drops another file's results.

    Returns:
        ``(all rows sorted by lead_id, inserted count, updated count)``.
    """
    merged = {key[0]: row for key, row in read_rows(path, ("lead_id",)).items()}
    inserted = updated = 0
    for record in records:
        if record.lead_id in merged:
            updated += 1
        else:
            inserted += 1
        merged[record.lead_id] = record_to_row(record, processed_at, run_id)
    rows = [merged[lead_id] for lead_id in sorted(merged)]
    write_rows_atomic(path, OUTPUT_COLUMNS, rows)
    return rows, inserted, updated


def write_review_queue(path: Path, rows: Iterable[Mapping[str, str]]) -> int:
    """Write the rows that need a person; returns how many."""
    queue = [
        {column: row[column] for column in REVIEW_QUEUE_COLUMNS}
        for row in rows
        if row["review_status"] != ReviewStatus.NOT_REQUIRED
    ]
    write_rows_atomic(path, REVIEW_QUEUE_COLUMNS, queue)
    return len(queue)


def upsert_quarantine(path: Path, source_file: str, issues: Sequence[RowIssue]) -> None:
    """Replace the quarantined rows of ``source_file``; rows of other files are kept."""
    kept = [
        row
        for key, row in read_rows(path, ("source_file", "row_number")).items()
        if key[0] != source_file
    ]
    fresh = [
        {"source_file": source_file, "row_number": str(i.row_number), "reason": _escape(i.reason)}
        for i in issues
    ]
    write_rows_atomic(path, QUARANTINE_COLUMNS, kept + fresh)
