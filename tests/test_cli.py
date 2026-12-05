"""Command line error reporting (FR-01, NFR-01)."""

import pytest

from lead_pipeline import __main__ as cli


@pytest.fixture
def run_cli(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "load_config", lambda: cfg)

    def _run(*lines):
        source = tmp_path / "in.csv"
        source.write_text("\n".join(lines) + "\n", encoding="utf-8")
        argv = ["lead_pipeline", "--input", str(source), "--output-dir", str(tmp_path / "out")]
        monkeypatch.setattr("sys.argv", argv)
        cli.main()

    return _run


def test_rejected_file_exits_with_a_short_message(run_cli):
    with pytest.raises(SystemExit) as exit_info:
        run_cli("company_name", "Acme")
    assert exit_info.value.code == "error: in.csv: missing required column(s) ['email']"


def test_setup_problem_exits_with_a_short_message(run_cli, cfg, monkeypatch):
    monkeypatch.delenv("ENABLE_AI_ENRICHMENT", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cfg["ai"]["enabled"] = True
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY is not set"):
        run_cli("email,company_name", "a@acme.example,Acme")


def test_unexpected_errors_keep_their_traceback(run_cli, monkeypatch):
    def bug(*args, **kwargs):
        raise RuntimeError("bug")

    monkeypatch.setattr(cli, "run_pipeline", bug)
    with pytest.raises(RuntimeError):
        run_cli("email,company_name")
