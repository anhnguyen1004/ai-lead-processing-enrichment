"""Compare pipeline output on data/input/leads.csv with the independent answer key."""

import csv

import pytest

from lead_pipeline.config import REPO_ROOT, load_config
from lead_pipeline.pipeline import process_batch

INPUT = REPO_ROOT / "data" / "input" / "leads.csv"
LABELS = REPO_ROOT / "data" / "input" / "leads_labels.csv"


@pytest.fixture(scope="module")
def comparison():
    cfg = load_config()
    batch = process_batch(INPUT, cfg)
    by_row = {r.row_number: r for r in batch.records}
    id_to_row = {r.lead_id: r.row_number for r in batch.records}
    with LABELS.open(newline="", encoding="utf-8-sig") as fh:
        labels = list(csv.DictReader(fh))
    return batch, by_row, id_to_row, labels


def _actual(rec, id_to_row) -> dict[str, str]:
    scored = rec.score is not None
    return {
        "expected_validation_status": rec.validation_status.value,
        "expected_validation_errors": ";".join(
            e.field.replace("company_name", "company") for e in rec.validation_errors
        ),
        "expected_email_normalized": rec.email_normalized,
        "expected_website_normalized": rec.website_normalized,
        "expected_country_normalized": rec.country_normalized,
        "expected_company_size_normalized": rec.company_size_normalized,
        "expected_duplicate_status": rec.duplicate_status.value,
        "expected_duplicate_of_row": str(id_to_row.get(rec.duplicate_of, "")),
        "expected_score": str(rec.score) if scored else "",
        "expected_score_band": rec.score_band if scored else "",
        "expected_score_completeness_pct": str(rec.score_completeness_pct) if scored else "",
        "expected_missing_factors": ";".join(rec.missing_factors),
        "expected_processing_status": rec.processing_status.value,
    }


def test_every_input_row_has_an_outcome(comparison):
    batch, by_row, _, labels = comparison
    assert len(batch.records) == len(labels) == 122
    assert not batch.quarantined and batch.blank_rows == 0


def test_pipeline_matches_labels(comparison):
    _, by_row, id_to_row, labels = comparison
    mismatches = []
    for label in labels:
        actual = _actual(by_row[int(label["row"])], id_to_row)
        for column, value in actual.items():
            if label[column] != value:
                mismatches.append(
                    f"row {label['row']} {column}: expected {label[column]!r} got {value!r}"
                )
    assert not mismatches, "\n".join(mismatches[:40]) + f"\n({len(mismatches)} mismatches)"
