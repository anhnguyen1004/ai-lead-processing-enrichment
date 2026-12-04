"""FR-10 Review queue: decide which records need a human and why.

Data problems and AI problems are kept apart: an AI-only problem never changes
``processing_status`` (decisions.md, 2026-11-29), it only makes the record an AI check.
"""

from lead_pipeline.models import (
    AIStatus,
    DuplicateStatus,
    LeadRecord,
    ProcessingStatus,
    ReviewStatus,
    ValidationStatus,
)


def assess_review(record: LeadRecord) -> tuple[ReviewStatus, list[str]]:
    """Return the review status and reasons for one record (FR-10).

    Pure: reasons are categories and field names only, never field values, so they are
    safe to log and to show in the output. INVALID and DUPLICATE records keep their own
    status and are not queued; a reviewer finds them by ``processing_status``.

    Args:
        record: A record after validation, duplicate detection, scoring and enrichment.

    Returns:
        ``DATA_REVIEW`` when data needs a person (listed first in the reasons), else
        ``AI_CHECK`` when only the AI result needs checking, else ``NOT_REQUIRED``.
    """
    data_reasons: list[str] = []
    if record.processing_status == ProcessingStatus.FAILED:
        data_reasons.append(f"processing_failed: {record.error_message}")
    elif record.validation_status == ValidationStatus.REVIEW:
        data_reasons.extend(f"{e.field}: {e.reason}" for e in record.validation_errors)
    if record.duplicate_status == DuplicateStatus.POSSIBLE_DUPLICATE:
        data_reasons.append(f"possible_duplicate_of: {record.duplicate_of}")

    ai_reasons: list[str] = []
    if record.ai_status in (AIStatus.UNCERTAIN, AIStatus.FAILED):
        retries = f" (retry runs: {record.retry_count})" if record.retry_count else ""
        ai_reasons.append(f"ai_{record.ai_status.lower()}: {record.ai_error}{retries}")

    if data_reasons:
        return ReviewStatus.DATA_REVIEW, data_reasons + ai_reasons
    if ai_reasons:
        return ReviewStatus.AI_CHECK, ai_reasons
    return ReviewStatus.NOT_REQUIRED, []
