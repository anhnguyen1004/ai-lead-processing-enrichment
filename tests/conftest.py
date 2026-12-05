"""Shared pytest fixtures."""

import copy

import pytest

from lead_pipeline.config import load_config
from lead_pipeline.models import LeadRecord
from lead_pipeline.pipeline import _build_record


@pytest.fixture(scope="session")
def _base_cfg():
    return load_config()


@pytest.fixture
def cfg(_base_cfg, tmp_path):
    """Fresh copy of the real config so tests can modify it safely.

    The throttle is off and logs go to the test's temp folder.
    """
    config = copy.deepcopy(_base_cfg)
    config["ai"]["call_interval_seconds"] = 0
    config["io"]["log_path"] = str(tmp_path / "logs")
    return config


@pytest.fixture
def make_record(cfg):
    """Build a normalized LeadRecord from raw canonical values (defaults = clean ICP lead)."""

    def _make(lead_id: str = "L-1", **overrides: str) -> LeadRecord:
        canonical = {
            "first_name": "Ana",
            "last_name": "Lee",
            "email": "ana@acme.example",
            "company_name": "Acme",
            "website": "https://www.acme.example",
            "country": "Canada",
            "job_title": "Head of Marketing",
            "company_size": "51-200",
            "industry": "Software / SaaS",
            "source": "Event",
            "notes": "",
        }
        canonical.update(overrides)
        return _build_record(lead_id, "t.csv", 1, canonical, {}, cfg)

    return _make
