"""FR-01 Input ingestion: load leads from CSV without dropping records."""

import csv
from dataclasses import dataclass, field
from pathlib import Path


class IngestError(Exception):
    """File-level failure: the whole input cannot be processed.

    ``category`` is safe to log; the message may contain paths or file content.
    """

    def __init__(self, message: str, category: str) -> None:
        super().__init__(message)
        self.category = category


@dataclass
class RowIssue:
    row_number: int  # 1-based data row (header excluded)
    reason: str


@dataclass
class IngestResult:
    """Every input row is exactly one of: a row in ``rows``, a blank, or a quarantined issue."""

    source_file: str
    header: list[str]
    rows: list[tuple[int, list[str]]] = field(default_factory=list)
    quarantined: list[RowIssue] = field(default_factory=list)
    blank_rows: int = 0

    @property
    def total_rows(self) -> int:
        return len(self.rows) + len(self.quarantined) + self.blank_rows


def read_csv(path: Path) -> IngestResult:
    """Read a CSV as strings, keeping row numbers for traceability (FR-01).

    Rows whose field count differs from the header are quarantined with a reason, never padded
    or dropped. Fully blank rows are skipped but counted.

    Raises:
        IngestError: If the file is unreadable, undecodable, or has no header.
    """
    try:
        with path.open(newline="", encoding="utf-8-sig") as fh:
            lines = list(csv.reader(fh))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise IngestError(f"cannot read {path.name}: {exc}", "unreadable_file") from exc
    if not lines or not any(cell.strip() for cell in lines[0]):
        raise IngestError(f"{path.name}: file is empty or has no header row", "no_header")

    header = lines[0]
    result = IngestResult(source_file=path.name, header=header)
    for row_number, values in enumerate(lines[1:], start=1):
        if all(not cell.strip() for cell in values):
            result.blank_rows += 1
        elif len(values) != len(header):
            result.quarantined.append(
                RowIssue(row_number, f"expected {len(header)} fields, found {len(values)}")
            )
        else:
            result.rows.append((row_number, values))
    return result
