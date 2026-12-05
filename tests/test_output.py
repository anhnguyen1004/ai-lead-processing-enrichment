"""FR-11/FR-13 output, upsert, reruns and retries (AT-15)."""

import csv
import hashlib
import json

import pytest

from lead_pipeline import output
from lead_pipeline.models import AIStatus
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


class QueueClient:
    """Returns queued replies in order; an Exception instance is raised instead."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = 0

    def complete_json(self, prompt, *, prompt_version):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def _write_input(path, notes=NOTES, extra_rows=()):
    rows = [
        "email,company_name,country,notes",
        f"a@one.example,One,Canada,{notes}",
        "b@two.example,Two,Atlantis,",
        "bad-email,Three,Canada,",
        *extra_rows,
    ]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def _rows(output_dir):
    with (output_dir / "processed_leads.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _by_company(output_dir):
    return {row["company_name"]: row for row in _rows(output_dir)}


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "in" / "leads_a.csv"
    path.parent.mkdir()
    _write_input(path)
    return path


@pytest.fixture
def out(tmp_path):
    return tmp_path / "out"


def test_every_input_row_has_an_output_row_with_a_status(source, out, cfg):
    run_pipeline(source, cfg, out)
    rows = _rows(out)
    assert len(rows) == 3
    assert {r["company_name"]: r["processing_status"] for r in rows} == {
        "One": "PROCESSED",
        "Two": "REVIEW_REQUIRED",
        "Three": "INVALID",
    }
    assert set(rows[0]) == set(output.OUTPUT_COLUMNS)


def test_at15_rerun_does_not_duplicate_rows(source, out, cfg):
    run_pipeline(source, cfg, out)
    first = _rows(out)
    summary = run_pipeline(source, cfg, out)
    second = _rows(out)
    assert len(second) == 3
    assert summary["rows_inserted"] == 0 and summary["rows_updated"] == 3

    def strip(rows):
        return [{k: v for k, v in r.items() if k not in ("processed_at", "run_id")} for r in rows]

    assert strip(first) == strip(second)


def test_second_file_keeps_first_files_rows(source, out, cfg, tmp_path):
    run_pipeline(source, cfg, out)
    other = tmp_path / "in" / "leads_b.csv"
    _write_input(other)
    summary = run_pipeline(other, cfg, out)
    assert len(_rows(out)) == 6
    assert summary["rows_from_other_runs"] == 3


def test_input_file_is_never_modified(source, out, cfg):
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    run_pipeline(source, cfg, out)
    run_pipeline(source, cfg, out)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before


def test_failed_write_keeps_the_previous_output(source, out, cfg, monkeypatch):
    run_pipeline(source, cfg, out)
    before = (out / "processed_leads.csv").read_bytes()

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(output.os, "replace", boom)
    with pytest.raises(OSError):
        run_pipeline(source, cfg, out)
    assert (out / "processed_leads.csv").read_bytes() == before
    assert not list(out.glob("*.tmp"))


def test_review_queue_lists_only_review_rows_with_reasons(source, out, cfg):
    summary = run_pipeline(source, cfg, out)
    with (out / "review_queue.csv").open(newline="", encoding="utf-8") as handle:
        queue = list(csv.DictReader(handle))
    assert summary["review_queue_rows"] == 1
    assert queue[0]["company_name"] == "Two"
    assert queue[0]["review_reasons"] == "country: unsupported country"


def test_formula_text_is_escaped_and_round_trips(make_record):
    rec = make_record(company_name="=HYPERLINK(1)")
    assert output.record_to_row(rec, "t")["company_name"] == "'=HYPERLINK(1)"
    assert output._unescape("'=HYPERLINK(1)") == "=HYPERLINK(1)"
    assert output._unescape("'normal") == "'normal"


def test_quarantined_rows_are_written_per_source_file(tmp_path, out, cfg):
    bad = tmp_path / "bad.csv"
    bad.write_text("email,company_name\na@one.example,One\nonly-one-field\n", encoding="utf-8")
    summary = run_pipeline(bad, cfg, out)
    assert summary["quarantined_rows"] == 1
    quarantine = (out / "quarantine.csv").read_text(encoding="utf-8")
    assert "bad.csv,2," in quarantine


def test_unchanged_input_reuses_the_ai_result_without_a_call(source, out, cfg):
    first = QueueClient(REPLY)
    assert run_pipeline(source, cfg, out, first)["ai_calls"] == 1
    second = QueueClient()
    summary = run_pipeline(source, cfg, out, second)
    assert second.calls == 0 and summary["ai_calls"] == 0
    row = _by_company(out)["One"]
    assert row["ai_status"] == "SUCCESS" and row["industry_category"] == "Software / SaaS"


def test_changed_input_calls_the_ai_again(source, out, cfg):
    run_pipeline(source, cfg, out, QueueClient(REPLY))
    _write_input(source, notes=NOTES + " Now also sells consulting.")
    client = QueueClient(REPLY)
    run_pipeline(source, cfg, out, client)
    assert client.calls == 1


def test_changed_prompt_version_calls_the_ai_again(source, out, cfg):
    run_pipeline(source, cfg, out, QueueClient(REPLY))
    cfg["prompt_version"] = "prompt-v9"
    client = QueueClient(REPLY)
    run_pipeline(source, cfg, out, client)
    assert client.calls == 1
    assert _by_company(out)["One"]["prompt_version"] == "prompt-v9"


def _failing_client(cfg):
    return QueueClient(*[TimeoutError()] * (cfg["ai"]["max_retries"] + 1))


def test_failed_ai_is_not_retried_without_the_toggle(source, out, cfg):
    run_pipeline(source, cfg, out, _failing_client(cfg))
    client = QueueClient(REPLY)
    run_pipeline(source, cfg, out, client)
    assert client.calls == 0
    assert _by_company(out)["One"]["ai_status"] == AIStatus.FAILED


def test_retry_failed_recovers_and_leaves_other_rows_alone(source, out, cfg):
    run_pipeline(source, cfg, out, _failing_client(cfg))
    before = _by_company(out)
    client = QueueClient(REPLY)
    summary = run_pipeline(source, cfg, out, client, retry_failed=True)
    after = _by_company(out)
    assert client.calls == 1 and summary["ai_calls"] == 1
    assert after["One"]["ai_status"] == "SUCCESS" and after["One"]["retry_count"] == "1"
    assert after["Two"]["ai_status"] == before["Two"]["ai_status"]


def test_retry_without_a_client_keeps_the_failure_and_the_retry_budget(
    source, out, cfg, monkeypatch
):
    monkeypatch.delenv("ENABLE_AI_ENRICHMENT", raising=False)
    cfg["ai"]["enabled"] = False
    run_pipeline(source, cfg, out, _failing_client(cfg))
    before = _by_company(out)["One"]
    run_pipeline(source, cfg, out, retry_failed=True)
    after = _by_company(out)["One"]
    assert after["retry_count"] == "0"
    assert after["ai_status"] == "FAILED" and after["ai_error"] == before["ai_error"]


def test_retry_runs_are_bounded_across_runs(source, out, cfg):
    cfg["ai"]["max_retry_runs"] = 2
    run_pipeline(source, cfg, out, _failing_client(cfg))
    for _ in range(2):
        run_pipeline(source, cfg, out, _failing_client(cfg), retry_failed=True)
    exhausted = QueueClient(REPLY)
    run_pipeline(source, cfg, out, exhausted, retry_failed=True)
    row = _by_company(out)["One"]
    assert exhausted.calls == 0
    assert row["ai_status"] == "FAILED" and row["retry_count"] == "2"
    assert "retry runs: 2" in row["review_reasons"]
