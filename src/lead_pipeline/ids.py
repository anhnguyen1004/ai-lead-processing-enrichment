"""FR-03 Stable record identification."""

import hashlib
from collections.abc import Sequence


class IdCollisionError(ValueError):
    pass


def make_lead_id(source_file: str, row_number: int, length: int = 12) -> str:
    """Derive a stable ID from file name and 1-based data-row position (FR-03).

    Never uses email, so duplicates keep distinct IDs and a corrected email keeps its ID.
    """
    digest = hashlib.sha1(f"{source_file}:{row_number}".encode()).hexdigest()
    return f"L-{digest[:length]}"


def assign_lead_ids(source_file: str, row_numbers: Sequence[int], length: int = 12) -> list[str]:
    """IDs for a batch; a collision is a hard error rather than a silent ID change.

    Raises:
        IdCollisionError: If any two rows map to the same ID.
    """
    ids = [make_lead_id(source_file, n, length) for n in row_numbers]
    seen: dict[str, int] = {}
    for row, lead_id in zip(row_numbers, ids, strict=True):
        if lead_id in seen:
            raise IdCollisionError(f"rows {seen[lead_id]} and {row} both map to {lead_id}")
        seen[lead_id] = row
    return ids
