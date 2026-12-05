"""FR-15 Per-run logs: one line per record and stage, plus an overall summary of the file.

Only IDs, row numbers, statuses, field names, counts and error categories may be passed in;
never field values, prompts, model replies or raw exception messages.
"""

import json
import logging
import re
import secrets
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

from lead_pipeline.enrich import CIRCUIT_OPEN
from lead_pipeline.ingest import RowIssue
from lead_pipeline.models import (
    AIStatus,
    DuplicateStatus,
    LeadRecord,
    ProcessingStatus,
    ReviewStatus,
)

_logger = logging.getLogger("lead_pipeline")


def new_run_id(started: datetime) -> str:
    return f"{started:%Y%m%dT%H%M%S}-{secrets.token_hex(3)}"


class RunLog:
    """Writes ``records.jsonl`` and ``summary.json``; warnings also reach ``logging``.

    Without a directory nothing is written to disk.
    """

    def __init__(self, directory: Path | None = None, run_id: str = "", input_file: str = ""):
        self.directory = directory
        self._context = {"run_id": run_id, "input_file": input_file}
        self._handle = None

    @classmethod
    def create(cls, root: Path, input_file: str, run_id: str) -> Self:
        """Open ``root/<input file stem>/<run_id>/``; an existing run folder is never reused.

        Raises:
            FileExistsError: The run folder already exists.
        """
        folder = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(input_file).stem).strip(".") or "input"
        directory = root / folder / run_id
        directory.mkdir(parents=True, exist_ok=False)
        log = cls(directory, run_id, input_file)
        log._handle = (directory / "records.jsonl").open("w", encoding="utf-8", buffering=1)
        return log

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        if self._handle:
            self._handle.close()

    def event(self, stage: str, status: str, *, level: int = logging.INFO, **fields: Any) -> None:
        entry = {
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "level": logging.getLevelName(level),
            **self._context,
            "stage": stage,
            "status": status,
            **{key: value for key, value in fields.items() if value not in (None, "")},
        }
        if self._handle:
            self._handle.write(json.dumps(entry) + "\n")
        if level >= logging.WARNING:
            _logger.log(
                level,
                "%s %s %s %s",
                stage,
                status,
                fields.get("lead_id", ""),
                fields.get("error_category", ""),
            )

    def record(
        self,
        rec: LeadRecord,
        stage: str,
        status: str,
        *,
        level: int = logging.INFO,
        **fields: Any,
    ) -> None:
        self.event(
            stage, status, level=level, lead_id=rec.lead_id, row_number=rec.row_number, **fields
        )

    def write_summary(self, summary: dict[str, Any]) -> None:
        if self.directory:
            text = json.dumps({**self._context, **summary}, indent=2)
            (self.directory / "summary.json").write_text(text, encoding="utf-8")


def _section(entries: list[dict[str, Any]]) -> dict[str, Any]:
    return {"count": len(entries), "records": entries}


def _entry(rec: LeadRecord, **fields: Any) -> dict[str, Any]:
    return {"lead_id": rec.lead_id, "row_number": rec.row_number, **fields}


def _outcome_entry(rec: LeadRecord) -> dict[str, Any]:
    if rec.processing_status == ProcessingStatus.FAILED:
        stage = "prepare" if rec.validation_status is None else "score"
        return _entry(rec, stage=stage, reasons=[rec.error_message])
    if rec.processing_status == ProcessingStatus.DUPLICATE:
        return _entry(rec, stage="dedupe", duplicate_of=rec.duplicate_of)
    reasons = [f"{e.field}: {e.reason}" for e in rec.validation_errors]
    stage = "validate"
    if rec.duplicate_status == DuplicateStatus.POSSIBLE_DUPLICATE:
        stage = "dedupe"
        reasons.append(f"possible_duplicate_of: {rec.duplicate_of}")
    return _entry(rec, stage=stage, reasons=reasons)


def _ai_entry(rec: LeadRecord) -> dict[str, Any]:
    return _entry(rec, reason=rec.ai_error, retry_count=rec.retry_count)


def build_record_report(records: Sequence[LeadRecord]) -> dict[str, Any]:
    """Group record IDs by outcome, review queue and AI status.

    Every record is in exactly one of ``outcomes``; PROCESSED records are only counted.
    """
    outcomes: dict[str, Any] = {
        ProcessingStatus.PROCESSED: {
            "count": sum(r.processing_status == ProcessingStatus.PROCESSED for r in records)
        }
    }
    for status in (
        ProcessingStatus.INVALID,
        ProcessingStatus.DUPLICATE,
        ProcessingStatus.REVIEW_REQUIRED,
        ProcessingStatus.FAILED,
    ):
        outcomes[status] = _section(
            [_outcome_entry(r) for r in records if r.processing_status == status]
        )
    review = {
        status: _section(
            [_entry(r, reasons=r.review_reasons) for r in records if r.review_status == status]
        )
        for status in (ReviewStatus.DATA_REVIEW, ReviewStatus.AI_CHECK)
    }
    skipped = [r for r in records if r.ai_status == AIStatus.SKIPPED]
    ai = {
        "success": sum(r.ai_status == AIStatus.SUCCESS for r in records),
        "uncertain": _section([_ai_entry(r) for r in records if r.ai_status == AIStatus.UNCERTAIN]),
        "failed": _section([_ai_entry(r) for r in records if r.ai_status == AIStatus.FAILED]),
        "skipped": {
            "count": len(skipped),
            "by_reason": dict(Counter(r.ai_error for r in skipped)),
            "circuit_open_records": [_entry(r) for r in skipped if r.ai_error == CIRCUIT_OPEN],
        },
    }
    return {"records_in_batch": len(records), "outcomes": outcomes, "review": review, "ai": ai}


def build_quarantine_report(quarantined: Sequence[RowIssue]) -> dict[str, Any]:
    return {
        "count": len(quarantined),
        "rows": [{"row_number": q.row_number, "reason": q.reason} for q in quarantined],
    }
