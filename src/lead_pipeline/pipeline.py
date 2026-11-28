"""Orchestration (FR-12, FR-14, FR-15, FR-16): run_id, per-record status, bounded retries, logging.

Statuses: NEW, PROCESSING, PROCESSED, REVIEW_REQUIRED, INVALID, DUPLICATE, FAILED.
"""

from enum import StrEnum


class ProcessingStatus(StrEnum):
    NEW = "NEW"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    INVALID = "INVALID"
    DUPLICATE = "DUPLICATE"
    FAILED = "FAILED"
