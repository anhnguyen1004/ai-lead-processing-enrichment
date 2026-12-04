"""FR-14 failure categories, throttle and circuit breaker (AT-13, AT-17)."""

import csv
import json

import pytest

from lead_pipeline.ai_client import call_error_category
from lead_pipeline.call_guard import CallGuard
from lead_pipeline.config import ConfigError, validate_config
from lead_pipeline.pipeline import run_pipeline

NOTES = "Builds subscription software that helps distributed teams manage workflows."
REPLY = json.dumps(
    {
        "industry_category": "Software / SaaS",
        "company_summary": "A workflow software company.",
        "business_relevance": "Could use demand generation.",
        "potential_use_case": "Content marketing for its product.",
        "confidence": "high",
        "limitations": "Based only on the supplied notes.",
    }
)


class ApiError(Exception):
    def __init__(self, status_code):
        super().__init__(status_code)
        self.status_code = status_code


class ScriptedClient:
    """Plays the scripted replies in order, then keeps answering with REPLY."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = 0

    def complete_json(self, prompt, *, prompt_version):
        self.calls += 1
        reply = self.replies.pop(0) if self.replies else REPLY
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def run(tmp_path, cfg):
    source = tmp_path / "leads.csv"
    rows = [f"p{n}@c{n}.example,Company {n},{NOTES}" for n in range(1, 6)]
    source.write_text("\n".join(["email,company_name,notes", *rows]) + "\n", encoding="utf-8")

    def _run(client, **kwargs):
        summary = run_pipeline(source, cfg, tmp_path / "out", client, **kwargs)
        lines = (tmp_path / "out" / "processed_leads.csv").read_text(encoding="utf-8")
        rows = csv.DictReader(lines.splitlines())
        return summary, sorted(rows, key=lambda row: int(row["row_number"]))

    return _run


def _column(rows, name):
    return [row[name] for row in rows]


@pytest.mark.parametrize(
    ("error", "category"),
    [
        (ApiError(401), "auth_error"),
        (ApiError(403), "auth_error"),
        (ApiError(429), "rate_limit"),
        (ApiError(500), "call_error"),
        (TimeoutError(), "timeout"),
        (RuntimeError(), "call_error"),
    ],
)
def test_call_errors_are_categorized(error, category):
    assert call_error_category(error) == category


def test_at13_timeout_is_bounded_and_the_batch_continues(run, cfg):
    attempts = cfg["ai"]["max_retries"] + 1
    client = ScriptedClient(*[TimeoutError()] * attempts)
    summary, rows = run(client)
    assert _column(rows, "ai_status") == ["FAILED"] + ["SUCCESS"] * 4
    assert rows[0]["ai_error"] == "timeout:TimeoutError"
    assert client.calls == attempts + 4
    assert not summary["circuit_breaker"]["open"]


def test_auth_error_stops_all_calls_without_retrying(run):
    client = ScriptedClient(ApiError(401))
    summary, rows = run(client)
    assert client.calls == 1
    assert _column(rows, "ai_status") == ["SKIPPED"] * 5
    assert _column(rows, "ai_error") == ["circuit_open"] * 5
    assert _column(rows, "processing_status") == ["PROCESSED"] * 5
    assert all(_column(rows, "score"))
    assert summary["circuit_breaker"] == {
        "open": True,
        "reason": "auth_error",
        "records_blocked": 5,
    }


def test_next_run_calls_the_blocked_records(run):
    run(ScriptedClient(ApiError(401)))
    summary, rows = run(ScriptedClient())
    assert _column(rows, "ai_status") == ["SUCCESS"] * 5
    assert _column(rows, "retry_count") == ["0"] * 5
    assert not summary["circuit_breaker"]["open"]


def test_repeated_rate_limits_open_the_breaker(run, cfg):
    attempts = cfg["ai"]["max_retries"] + 1
    trip = cfg["ai"]["rate_limit_trip_after"]
    client = ScriptedClient(*[ApiError(429)] * (attempts * trip))
    summary, rows = run(client)
    assert client.calls == attempts * trip
    assert _column(rows, "ai_status") == ["FAILED"] * 3 + ["SKIPPED"] * 2
    assert summary["circuit_breaker"] == {
        "open": True,
        "reason": "rate_limit",
        "records_blocked": 2,
    }


def test_a_success_resets_the_rate_limit_streak(run, cfg):
    failed = [ApiError(429)] * (cfg["ai"]["max_retries"] + 1)
    summary, rows = run(ScriptedClient(*failed, *failed, REPLY, *failed, *failed))
    assert _column(rows, "ai_status") == ["FAILED", "FAILED", "SUCCESS", "FAILED", "FAILED"]
    assert not summary["circuit_breaker"]["open"]


@pytest.mark.parametrize("breaker_error", [ApiError(401), ApiError(403)])
def test_blocked_retries_keep_the_earlier_failure_and_budget(run, breaker_error):
    _, before = run(ScriptedClient(*["garbage"] * 15))
    summary, after = run(ScriptedClient(breaker_error), retry_failed=True)
    assert _column(after, "ai_status") == ["FAILED"] * 5
    assert _column(after, "ai_error") == _column(before, "ai_error")
    assert _column(after, "retry_count") == ["0"] * 5
    assert summary["circuit_breaker"]["records_blocked"] == 5


def test_earlier_results_are_reused_while_the_breaker_is_open(run, cfg):
    failed = ["garbage"] * (cfg["ai"]["max_retries"] + 1)
    run(ScriptedClient(*failed))
    _, rows = run(ScriptedClient(ApiError(401)), retry_failed=True)
    assert _column(rows, "ai_status") == ["FAILED"] + ["SUCCESS"] * 4


def test_throttle_spaces_out_every_call():
    now, slept = [100.0], []

    def sleep(seconds):
        slept.append(seconds)
        now[0] += seconds

    guard = CallGuard(
        ScriptedClient(),
        interval_seconds=2.0,
        rate_limit_trip_after=3,
        sleep=sleep,
        clock=lambda: now[0],
    )
    guard.complete_json("p", prompt_version="v")
    now[0] += 0.5
    guard.complete_json("p", prompt_version="v")
    now[0] += 5
    guard.complete_json("p", prompt_version="v")
    assert slept == [1.5]


@pytest.mark.parametrize(
    ("setting", "value"), [("call_interval_seconds", -1), ("rate_limit_trip_after", 0)]
)
def test_invalid_guard_settings_are_rejected(cfg, setting, value):
    cfg["ai"][setting] = value
    with pytest.raises(ConfigError, match=setting):
        validate_config(cfg)
