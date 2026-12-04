"""Shared record model and status enums."""

from enum import StrEnum

from pydantic import BaseModel, Field


class ProcessingStatus(StrEnum):
    NEW = "NEW"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    INVALID = "INVALID"
    DUPLICATE = "DUPLICATE"
    FAILED = "FAILED"


class ValidationStatus(StrEnum):
    VALID = "VALID"
    REVIEW = "REVIEW"
    INVALID = "INVALID"


class DuplicateStatus(StrEnum):
    UNIQUE = "UNIQUE"
    DUPLICATE = "DUPLICATE"
    POSSIBLE_DUPLICATE = "POSSIBLE_DUPLICATE"
    NOT_CHECKED = "NOT_CHECKED"


class AIStatus(StrEnum):
    SUCCESS = "SUCCESS"
    UNCERTAIN = "UNCERTAIN"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class ReviewStatus(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    DATA_REVIEW = "DATA_REVIEW"
    AI_CHECK = "AI_CHECK"


class FieldError(BaseModel):
    field: str
    reason: str


class LeadRecord(BaseModel):
    """One lead, with originals kept apart from normalized values (FR-05)."""

    lead_id: str
    source_file: str
    row_number: int
    extra_fields: dict[str, str] = Field(default_factory=dict)  # unknown input columns

    first_name: str = ""
    last_name: str = ""
    company_name: str = ""
    job_title: str = ""
    industry: str = ""
    source: str = ""
    notes: str = ""  # untrusted free text, passed through unchanged
    email_original: str = ""
    email_normalized: str = ""
    website_original: str = ""
    website_normalized: str = ""
    country_original: str = ""
    country_normalized: str = ""
    company_size_original: str = ""
    company_size_normalized: str = "UNKNOWN"

    validation_status: ValidationStatus | None = None
    validation_errors: list[FieldError] = Field(default_factory=list)
    duplicate_status: DuplicateStatus = DuplicateStatus.NOT_CHECKED
    duplicate_of: str = ""
    score: int | None = None  # None = not scored (never 0 as a stand-in)
    score_band: str = ""
    score_completeness_pct: int | None = None
    score_reasons: str = ""
    missing_factors: list[str] = Field(default_factory=list)
    rule_version: str = ""
    processing_status: ProcessingStatus = ProcessingStatus.NEW
    review_status: ReviewStatus = ReviewStatus.NOT_REQUIRED
    review_reasons: list[str] = Field(default_factory=list)
    error_message: str = ""

    ai_status: AIStatus = AIStatus.SKIPPED
    ai_error: str = ""  # failure or skip category; never raw model or provider text
    ai_model: str = ""
    ai_prompt_version: str = ""
    ai_attempts: int = 0
    ai_input_hash: str = ""  # fingerprint of what the model saw; lets a rerun reuse a result
    retry_count: int = 0  # retry runs spent on a failed AI result, persisted across runs
    ai_industry_category: str = ""
    ai_company_summary: str = ""
    ai_business_relevance: str = ""
    ai_potential_use_case: str = ""
    ai_confidence: str = ""  # the model's own claim, kept for transparency, not trusted
    ai_limitations: str = ""
