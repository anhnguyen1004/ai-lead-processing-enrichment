"""FR-06 duplicate detection and FR-07 scoring (AT-05, AT-06, AT-08, AT-09, AT-18)."""

import pytest

from lead_pipeline.config import ConfigError, validate_config
from lead_pipeline.dedupe import detect_duplicates
from lead_pipeline.models import DuplicateStatus as D
from lead_pipeline.models import ValidationStatus
from lead_pipeline.pipeline import ProcessingStatus, derive_status
from lead_pipeline.scoring import score_record
from lead_pipeline.validate import validate_record


def _valid(rec, cfg):
    rec.validation_status, rec.validation_errors = validate_record(rec, cfg)
    return rec


def test_at05_same_normalized_email_group_of_three(make_record, cfg):
    recs = [
        _valid(make_record("A", email="x@acme.example"), cfg),
        _valid(make_record("B", email=" X@ACME.example", first_name="Bo"), cfg),
        _valid(make_record("C", email="x@acme.example", first_name="Cy"), cfg),
    ]
    out = detect_duplicates(recs)
    assert out == {"A": (D.UNIQUE, ""), "B": (D.DUPLICATE, "A"), "C": (D.DUPLICATE, "A")}


def test_at06_same_name_company_different_email_is_possible_only(make_record, cfg):
    recs = [
        _valid(make_record("A", email="a1@acme.example"), cfg),
        _valid(make_record("B", email="a2@acme.example"), cfg),
    ]
    out = detect_duplicates(recs)
    assert out["A"] == (D.UNIQUE, "") and out["B"] == (D.POSSIBLE_DUPLICATE, "A")


def test_negative_controls_are_unique(make_record, cfg):
    recs = [
        _valid(make_record("A", email="a@x.example"), cfg),
        _valid(make_record("B", email="b@x.example", company_name="Other"), cfg),
        _valid(make_record("C", email="c@x.example", first_name="Zed"), cfg),
    ]
    assert {v[0] for v in detect_duplicates(recs).values()} == {D.UNIQUE}


def test_invalid_not_checked_and_nameless_not_name_matched(make_record, cfg):
    recs = [
        _valid(make_record("A", email="bad"), cfg),
        _valid(make_record("B", email="b@x.example", first_name="", last_name=""), cfg),
        _valid(make_record("C", email="c@x.example", first_name="", last_name=""), cfg),
    ]
    out = detect_duplicates(recs)
    assert out["A"][0] == D.NOT_CHECKED and out["B"][0] == out["C"][0] == D.UNIQUE


def test_every_record_gets_an_outcome(make_record, cfg):
    recs = [_valid(make_record(f"L{i}", email=f"e{i % 2}@x.example"), cfg) for i in range(5)]
    assert set(detect_duplicates(recs)) == {r.lead_id for r in recs}


def test_status_derivation():
    V = ValidationStatus
    assert derive_status(V.INVALID, D.NOT_CHECKED) == ProcessingStatus.INVALID
    assert derive_status(V.VALID, D.DUPLICATE) == ProcessingStatus.DUPLICATE
    assert derive_status(V.VALID, D.POSSIBLE_DUPLICATE) == ProcessingStatus.REVIEW_REQUIRED
    assert derive_status(V.REVIEW, D.UNIQUE) == ProcessingStatus.REVIEW_REQUIRED
    assert derive_status(V.VALID, D.UNIQUE) == ProcessingStatus.PROCESSED


def test_at08_full_match_is_high_with_reasons(make_record, cfg):
    result = score_record(make_record(country="USA", company_size="51-200"), cfg)
    assert result.score == 100 and result.band == "HIGH" and result.completeness_pct == 100
    assert "target_industry: match" in result.reasons
    assert result.rule_version == cfg["rule_version"]


def test_at09_missing_data_is_incomplete_not_negative(make_record, cfg):
    result = score_record(make_record(industry="", job_title=""), cfg)
    assert result.score == 50 and result.completeness_pct == 50
    assert result.missing_factors == ["target_industry", "target_role"]
    assert "INCOMPLETE" in result.reasons


def test_non_icp_industry_is_evaluable_zero(make_record, cfg):
    result = score_record(make_record(industry="Manufacturing"), cfg)
    assert "target_industry" not in result.missing_factors and result.score == 70


def test_industry_alias_matches(make_record, cfg):
    assert "target_industry: match" in score_record(make_record(industry=" SaaS "), cfg).reasons


@pytest.mark.parametrize(
    ("title", "matches"),
    [("Head of Marketing", True), ("CEO", True), ("Salesforce Developer", False), ("CFO", False)],
)
def test_role_matching_is_whole_word(make_record, cfg, title, matches):
    reasons = score_record(make_record(job_title=title), cfg).reasons
    assert ("target_role: match" in reasons) is matches


@pytest.mark.parametrize(
    ("industry", "size", "country", "title", "score", "band"),
    [
        ("Software / SaaS", "51-200", "Canada", "Clerk", 80, "HIGH"),
        ("Software / SaaS", "51-200", "France", "CEO", 75, "HIGH"),
        ("Software / SaaS", "1-10", "France", "CEO", 50, "MEDIUM"),
        ("Other", "51-200", "France", "Clerk", 25, "LOW"),
    ],
)
def test_bands(make_record, cfg, industry, size, country, title, score, band):
    result = score_record(
        make_record(industry=industry, company_size=size, country=country, job_title=title), cfg
    )
    assert (result.score, result.band) == (score, band)


@pytest.mark.parametrize(("high", "score", "band"), [(50, 50, "HIGH"), (51, 50, "MEDIUM")])
def test_band_boundary_is_inclusive(make_record, cfg, high, score, band):
    cfg["scoring"]["bands"]["high"] = high
    rec = make_record(
        industry="Software / SaaS", company_size="1-10", country="France", job_title="CEO"
    )
    result = score_record(rec, cfg)
    assert (result.score, result.band) == (score, band)


def test_at18_weight_change_changes_score_predictably(make_record, cfg):
    rec = make_record(industry="Other", company_size="1-10", country="France", job_title="CEO")
    assert score_record(rec, cfg).score == 20
    cfg["scoring"]["weights"].update(target_role=30, target_industry=20)
    assert score_record(rec, cfg).score == 30


def test_scoring_is_deterministic(make_record, cfg):
    rec = make_record()
    assert score_record(rec, cfg) == score_record(rec, cfg)


def test_config_rejects_bad_weights_and_bands(cfg):
    cfg["scoring"]["weights"]["target_role"] = 5
    with pytest.raises(ConfigError, match="sum to 100"):
        validate_config(cfg)
    cfg["scoring"]["weights"]["target_role"] = 20
    cfg["scoring"]["bands"]["medium"] = 90
    with pytest.raises(ConfigError, match="bands"):
        validate_config(cfg)
