"""FR-04 Data validation: field-level checks; record errors with field + reason.

Validation checks format only. It never claims an email is deliverable.
"""

import re
from typing import Any

from lead_pipeline.models import FieldError, LeadRecord, ValidationStatus
from lead_pipeline.normalize import normalize_company_size, normalize_country, normalize_website

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$")


def validate_record(
    record: LeadRecord, cfg: dict[str, Any]
) -> tuple[ValidationStatus, list[FieldError]]:
    """Validate one record's originals against the rules (pure, no I/O).

    INVALID: a required field is blank, or the email format is malformed. Short-circuits.
    REVIEW: an optional field is present but cannot be normalized (website, country, size).
    VALID: otherwise. Blank optional fields are allowed.
    """
    errors: list[FieldError] = []
    original = {"email": record.email_original, "company_name": record.company_name}
    for name in cfg["required_fields"]:
        if not original[name].strip():
            errors.append(FieldError(field=name, reason="required field is blank"))
    email = record.email_normalized
    if email and not _EMAIL_RE.match(email):
        errors.append(FieldError(field="email", reason="invalid email format"))
    if errors:
        return ValidationStatus.INVALID, errors

    if normalize_website(record.website_original) is None:
        errors.append(FieldError(field="website", reason="unparseable website"))
    if normalize_country(record.country_original, cfg["country_aliases"]) is None:
        errors.append(FieldError(field="country", reason="unsupported country"))
    if normalize_company_size(record.company_size_original, cfg["company_size_categories"]) is None:
        errors.append(FieldError(field="company_size", reason="unsupported company size"))
    return (ValidationStatus.REVIEW if errors else ValidationStatus.VALID), errors
