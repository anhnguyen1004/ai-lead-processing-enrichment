"""FR-10 review queue routing."""

from lead_pipeline.models import (
    AIStatus,
    DuplicateStatus,
    FieldError,
    ProcessingStatus,
    ReviewStatus,
    ValidationStatus,
)
from lead_pipeline.review import assess_review


def test_clean_record_needs_no_review(make_record):
    rec = make_record()
    rec.validation_status = ValidationStatus.VALID
    rec.ai_status = AIStatus.SUCCESS
    assert assess_review(rec) == (ReviewStatus.NOT_REQUIRED, [])


def test_validation_review_lists_each_field_error(make_record):
    rec = make_record()
    rec.validation_status = ValidationStatus.REVIEW
    rec.validation_errors = [
        FieldError(field="country", reason="unsupported country"),
        FieldError(field="website", reason="unparseable website"),
    ]
    status, reasons = assess_review(rec)
    assert status == ReviewStatus.DATA_REVIEW
    assert reasons == ["country: unsupported country", "website: unparseable website"]


def test_at06_possible_duplicate_points_at_earlier_record(make_record):
    rec = make_record()
    rec.duplicate_status = DuplicateStatus.POSSIBLE_DUPLICATE
    rec.duplicate_of = "L-0"
    assert assess_review(rec) == (ReviewStatus.DATA_REVIEW, ["possible_duplicate_of: L-0"])


def test_failed_record_is_routed_with_safe_error(make_record):
    rec = make_record()
    rec.processing_status = ProcessingStatus.FAILED
    rec.error_message = "ValueError while scoring"
    assert assess_review(rec) == (
        ReviewStatus.DATA_REVIEW,
        ["processing_failed: ValueError while scoring"],
    )


def test_at11_uncertain_ai_is_an_ai_check_not_a_data_review(make_record):
    rec = make_record()
    rec.ai_status = AIStatus.UNCERTAIN
    rec.ai_error = "low_confidence"
    assert assess_review(rec) == (ReviewStatus.AI_CHECK, ["ai_uncertain: low_confidence"])


def test_at12_failed_ai_is_an_ai_check(make_record):
    rec = make_record()
    rec.ai_status = AIStatus.FAILED
    rec.ai_error = "invalid_json"
    assert assess_review(rec) == (ReviewStatus.AI_CHECK, ["ai_failed: invalid_json"])


def test_data_review_keeps_ai_reasons_after_data_reasons(make_record):
    rec = make_record()
    rec.duplicate_status = DuplicateStatus.POSSIBLE_DUPLICATE
    rec.duplicate_of = "L-0"
    rec.ai_status = AIStatus.FAILED
    rec.ai_error = "invalid_json"
    status, reasons = assess_review(rec)
    assert status == ReviewStatus.DATA_REVIEW
    assert reasons == ["possible_duplicate_of: L-0", "ai_failed: invalid_json"]


def test_invalid_and_duplicate_are_not_queued(make_record):
    rec = make_record()
    rec.validation_status = ValidationStatus.INVALID
    rec.validation_errors = [FieldError(field="email", reason="invalid email format")]
    assert assess_review(rec)[0] == ReviewStatus.NOT_REQUIRED
    rec.duplicate_status = DuplicateStatus.DUPLICATE
    assert assess_review(rec)[0] == ReviewStatus.NOT_REQUIRED


def test_process_batch_sets_review_fields(tmp_path, cfg):
    from lead_pipeline.pipeline import process_batch

    csv = tmp_path / "in.csv"
    csv.write_text(
        "email,company_name,country\n"
        "a@one.example,One,Canada\n"
        "b@two.example,Two,Atlantis\n"
        "not-an-email,Three,Canada\n",
        encoding="utf-8",
    )
    by_company = {r.company_name: r for r in process_batch(csv, cfg).records}
    assert by_company["One"].review_status == ReviewStatus.NOT_REQUIRED
    assert by_company["Two"].review_status == ReviewStatus.DATA_REVIEW
    assert by_company["Two"].review_reasons == ["country: unsupported country"]
    assert by_company["Three"].review_status == ReviewStatus.NOT_REQUIRED
