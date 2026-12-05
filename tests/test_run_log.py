"""FR-15 run logs: traceability and no sensitive data (AT-20)."""

import csv
import json

import pytest

from lead_pipeline.ingest import IngestError
from lead_pipeline.pipeline import run_pipeline

SECRET = "sk-ant-FAKE-SECRET"
NOTES = "Zebrawood builds subscription software for distributed teams."
PRIVATE = ("Quillon", "Vantablack", "quillon@zebrawood.example", "Zebrawood", SECRET)


class ApiError(Exception):
    def __init__(self, status_code):
        super().__init__(f"request with key {SECRET} failed")
        self.status_code = status_code


class FailingClient:
    def __init__(self, error):
        self.error = error

    def complete_json(self, prompt, *, prompt_version):
        raise self.error


class EchoClient:
    def complete_json(self, prompt, *, prompt_version):
        return f"not json {prompt} {SECRET}"


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "my leads.csv"
    person = f"Quillon,Vantablack,quillon@zebrawood.example,Zebrawood,Canada,{NOTES}"
    path.write_text(
        "first_name,last_name,email,company_name,country,notes\n"
        f"{person}\n"
        f"{person}\n"
        "Quillon,Vantablack,not-an-email,Zebrawood,Canada,\n"
        "Quillon,Vantablack,other@zebrawood.example,Other,Atlantis,\n"
        "ragged,row\n",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def run(source, cfg, tmp_path):
    def _run(client=None, **kwargs):
        summary = run_pipeline(source, cfg, tmp_path / "out", client, **kwargs)
        return summary, tmp_path / "logs" / "my_leads" / summary["run_id"]

    return _run


def _events(folder):
    lines = (folder / "records.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def _summary(folder):
    return json.loads((folder / "summary.json").read_text(encoding="utf-8"))


def _output(tmp_path):
    with (tmp_path / "out" / "processed_leads.csv").open(newline="", encoding="utf-8") as handle:
        return sorted(csv.DictReader(handle), key=lambda row: int(row["row_number"]))


def test_at20_one_record_can_be_traced_through_every_stage(run, tmp_path):
    summary, folder = run(EchoClient())
    first = _output(tmp_path)[0]
    assert first["run_id"] == summary["run_id"]
    trace = [e for e in _events(folder) if e.get("lead_id") == first["lead_id"]]
    assert [e["stage"] for e in trace] == [
        "validate",
        "dedupe",
        "score",
        *["ai_attempt"] * 3,
        "enrich",
        "result",
    ]
    enrich = trace[-2]
    assert (enrich["status"], enrich["action"], enrich["attempts"]) == ("FAILED", "called", 3)
    assert enrich["error_category"] == "invalid_json" and enrich["retry_count"] == 0
    for event in trace:
        assert event["run_id"] == summary["run_id"]
        assert event["input_file"] == "my leads.csv" and event["row_number"] == 1
        assert event["timestamp"] and event["status"]


@pytest.mark.parametrize("client", [EchoClient(), FailingClient(ApiError(401))])
def test_at20_logs_hold_no_personal_data_or_secrets(client, run, caplog):
    _, folder = run(client)
    text = "".join(path.read_text(encoding="utf-8") for path in folder.iterdir()) + caplog.text
    for value in PRIVATE:
        assert value not in text


def test_summary_accounts_for_every_record(run):
    summary, folder = run(EchoClient())
    report = _summary(folder)
    assert report["run_status"] == "COMPLETED" and len(report["input_sha256"]) == 64
    assert sum(o["count"] for o in report["outcomes"].values()) == report["records_in_batch"] == 4
    assert report["outcomes"]["INVALID"]["records"][0]["reasons"] == ["email: invalid email format"]
    assert report["outcomes"]["DUPLICATE"]["records"][0]["stage"] == "dedupe"
    assert report["outcomes"]["REVIEW_REQUIRED"]["records"][0]["stage"] == "validate"
    assert report["review"]["DATA_REVIEW"]["count"] == 1
    assert report["review"]["AI_CHECK"]["count"] == 1
    assert report["ai"]["failed"]["records"][0]["reason"] == "invalid_json"
    assert report["ai"]["calls"] == summary["ai_calls"] == 3
    assert report["quarantined"]["rows"][0]["row_number"] == 5


def test_rerun_keeps_earlier_logs_and_records_reuse(run):
    _, first = run(EchoClient())
    original = (first / "records.jsonl").read_bytes()
    _, second = run(EchoClient())
    assert first != second
    assert (first / "records.jsonl").read_bytes() == original
    assert _summary(first)["input_sha256"] == _summary(second)["input_sha256"]
    actions = [e["action"] for e in _events(second) if e["stage"] == "enrich"]
    assert actions == ["reused", "skipped"]


def test_breaker_opening_is_logged(run, caplog):
    _, folder = run(FailingClient(ApiError(401)))
    opened = [e for e in _events(folder) if e["stage"] == "circuit_breaker"]
    assert [(e["status"], e["error_category"]) for e in opened] == [("OPEN", "auth_error")]
    report = _summary(folder)
    assert report["ai"]["circuit_breaker"]["reason"] == "auth_error"
    assert report["ai"]["skipped"]["by_reason"]["circuit_open"] == 1
    assert "circuit_breaker OPEN" in caplog.text


def test_rejected_file_still_gets_a_failed_summary(cfg, tmp_path):
    source = tmp_path / "no_email.csv"
    source.write_text("company_name\nZebrawood\n", encoding="utf-8")
    with pytest.raises(IngestError):
        run_pipeline(source, cfg, tmp_path / "out")
    (folder,) = (tmp_path / "logs" / "no_email").iterdir()
    report = _summary(folder)
    assert report["run_status"] == "FAILED"
    assert report["failure_reason"] == "missing_required_column: email"
    assert [e["status"] for e in _events(folder)] == ["STARTED", "FAILED"]
    assert not (tmp_path / "out").exists()
