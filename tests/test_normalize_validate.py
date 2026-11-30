"""FR-05 normalization and FR-04 validation (AT-01..04, AT-07)."""

import pytest

from lead_pipeline.models import ValidationStatus
from lead_pipeline.normalize import (
    normalize_company_size,
    normalize_country,
    normalize_email,
    normalize_website,
)
from lead_pipeline.validate import validate_record

CATS = ["1-10", "11-50", "51-200", "201-500", "501-1000", "1000+", "UNKNOWN"]


def test_email_trim_and_lowercase():
    assert normalize_email("  Ana@Acme.EXAMPLE ") == "ana@acme.example"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://www.Acme.Example/", "acme.example"),
        ("HTTP://acme.example/about?x=1", "acme.example"),
        ("  acme.example  ", "acme.example"),
        ("www.acme.example", "acme.example"),
        ("", ""),
        ("n/a", None),
        ("acme example", None),
        ("htp://acme.example", None),
    ],
)
def test_at04_website(raw, expected):
    assert normalize_website(raw) == expected


def test_website_never_upgrades_scheme_and_is_idempotent():
    out = normalize_website("http://acme.example")
    assert out == "acme.example" and normalize_website(out) == out


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("USA", "United States"), (" u.k. ", "United Kingdom"), ("", ""), ("Atlantis", None)],
)
def test_country(raw, expected, cfg):
    assert normalize_country(raw, cfg["country_aliases"]) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("11-50", "11-50"),
        ("11 - 50", "11-50"),
        ("11 to 50", "11-50"),
        ("11–50", "11-50"),
        ("50", "11-50"),
        ("1500", "1000+"),
        ("", "UNKNOWN"),
        ("10-50", None),
        ("500+", None),
        ("huge", None),
        ("approx. 200 employees", None),
    ],
)
def test_company_size(raw, expected):
    assert normalize_company_size(raw, CATS) == expected


def test_at01_valid_record(make_record, cfg):
    status, errors = validate_record(make_record(), cfg)
    assert status == ValidationStatus.VALID and errors == []


@pytest.mark.parametrize("email", ["", "   ", "no-at-sign", "a@b", "a@.example", "a b@c.example"])
def test_at02_at03_bad_email_is_invalid(make_record, cfg, email):
    status, errors = validate_record(make_record(email=email), cfg)
    assert status == ValidationStatus.INVALID
    assert errors[0].field == "email" and errors[0].reason


def test_blank_company_is_invalid(make_record, cfg):
    status, errors = validate_record(make_record(company_name="  "), cfg)
    assert status == ValidationStatus.INVALID and errors[0].field == "company_name"


def test_at07_unsupported_values_need_review_with_field_errors(make_record, cfg):
    rec = make_record(country="Atlantis", company_size="huge", website="n/a")
    status, errors = validate_record(rec, cfg)
    assert status == ValidationStatus.REVIEW
    assert {e.field for e in errors} == {"country", "company_size", "website"}


def test_blank_optional_fields_are_valid(make_record, cfg):
    rec = make_record(website="", country="", company_size="", job_title="", industry="")
    assert validate_record(rec, cfg)[0] == ValidationStatus.VALID


def test_originals_preserved_beside_normalized(make_record):
    rec = make_record(email=" Ana@ACME.example ", website=" HTTP://WWW.Acme.Example/x ")
    assert rec.email_original == " Ana@ACME.example "
    assert rec.email_normalized == "ana@acme.example"
    assert rec.website_original == " HTTP://WWW.Acme.Example/x "
    assert rec.website_normalized == "acme.example"
