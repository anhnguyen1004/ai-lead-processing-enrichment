import lead_pipeline
from lead_pipeline.ai_client import StubAIClient
from lead_pipeline.pipeline import ProcessingStatus


def test_package_imports():
    assert lead_pipeline.__version__


def test_stub_ai_client_returns_canned_response():
    assert StubAIClient('{"a": 1}').complete_json("x", prompt_version="v0") == '{"a": 1}'


def test_statuses_match_brd_fr12():
    assert {s.value for s in ProcessingStatus} == {
        "NEW",
        "PROCESSING",
        "PROCESSED",
        "REVIEW_REQUIRED",
        "INVALID",
        "DUPLICATE",
        "FAILED",
    }
