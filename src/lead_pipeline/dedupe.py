"""FR-06 Duplicate detection.

Exact normalized email = duplicate; first+last+company = possible match (review). Never auto-merge.
"""

from collections.abc import Sequence

from lead_pipeline.models import DuplicateStatus, LeadRecord, ValidationStatus


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


def detect_duplicates(records: Sequence[LeadRecord]) -> dict[str, tuple[DuplicateStatus, str]]:
    """Classify every record as UNIQUE / DUPLICATE / POSSIBLE_DUPLICATE / NOT_CHECKED.

    Input order decides the primary: the earliest valid record of a group stays UNIQUE.
    Pass 1 groups by normalized email (DUPLICATE). Pass 2 groups the remaining UNIQUE
    records by first+last+company (the later one is POSSIBLE_DUPLICATE); records with no
    person name are never name-matched. Nothing is merged or removed.

    Returns:
        ``lead_id -> (status, duplicate_of lead_id or "")`` for every input record.
    """
    result: dict[str, tuple[DuplicateStatus, str]] = {}
    by_email: dict[str, str] = {}
    for rec in records:
        if rec.validation_status not in (ValidationStatus.VALID, ValidationStatus.REVIEW):
            result[rec.lead_id] = (DuplicateStatus.NOT_CHECKED, "")
        elif rec.email_normalized in by_email:
            result[rec.lead_id] = (DuplicateStatus.DUPLICATE, by_email[rec.email_normalized])
        else:
            by_email[rec.email_normalized] = rec.lead_id
            result[rec.lead_id] = (DuplicateStatus.UNIQUE, "")

    by_name: dict[tuple[str, str, str], str] = {}
    for rec in records:
        if result[rec.lead_id][0] != DuplicateStatus.UNIQUE:
            continue
        key = (_key(rec.first_name), _key(rec.last_name), _key(rec.company_name))
        if not (key[0] or key[1]):
            continue
        if key in by_name:
            result[rec.lead_id] = (DuplicateStatus.POSSIBLE_DUPLICATE, by_name[key])
        else:
            by_name[key] = rec.lead_id
    return result
