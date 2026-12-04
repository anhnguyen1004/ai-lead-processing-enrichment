"""Manual AI evaluation on data/eval (FR-08/FR-09, AT-10..12). Calls the real provider API.

Usage: python scripts/run_ai_eval.py [--model MODEL]
Needs ANTHROPIC_API_KEY. Prints measured results only; the labels never reach the model.
"""

import argparse
import csv
import re
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

from lead_pipeline.ai_client import ClaudeClient
from lead_pipeline.config import REPO_ROOT, load_config
from lead_pipeline.enrich import CIRCUIT_OPEN, enrich_record
from lead_pipeline.models import AIStatus
from lead_pipeline.pipeline import _build_record

EVAL_DIR = REPO_ROOT / "data" / "eval"
INPUT_TO_CANONICAL = {
    "company_name": "company_name",
    "website": "website",
    "source_industry": "industry",
    "country": "country",
    "company_size": "company_size",
    "notes": "notes",
}


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _enriched(row: dict[str, str], client, cfg):
    canonical = {
        "first_name": "", "last_name": "", "email": "", "job_title": "", "source": "",
        "website": "", "country": "", "company_size": "", "industry": "", "notes": "",
        "company_name": "",
    }  # fmt: skip
    canonical.update({INPUT_TO_CANONICAL[k]: v for k, v in row.items() if k in INPUT_TO_CANONICAL})
    rec = _build_record(row["id"], "eval", 0, canonical, {}, cfg)
    enrich_record(rec, client, cfg)
    if rec.ai_error == CIRCUIT_OPEN:
        raise SystemExit("authentication failed: check ANTHROPIC_API_KEY; no results to report")
    return rec


def _classification(client, cfg) -> None:
    labels = {r["id"]: r for r in _read(EVAL_DIR / "ai_eval_labels.csv")}
    outcomes, correct, classify_total = Counter(), 0, 0
    abstain_total = abstained = 0
    for row in _read(EVAL_DIR / "ai_eval_inputs.csv"):
        label, rec = labels[row["id"]], _enriched(row, client, cfg)
        outcomes[rec.ai_status] += 1
        if label["expected_behavior"] == "ABSTAIN":
            abstain_total += 1
            abstained += rec.ai_status != AIStatus.SUCCESS
            continue
        classify_total += 1
        accepted = {
            label["expected_category"],
            *filter(None, label["acceptable_alternates"].split("|")),
        }
        correct += rec.ai_industry_category in accepted
    print(f"classification: {correct}/{classify_total} correct; ai_status counts {dict(outcomes)}")
    print(f"abstention: {abstained}/{abstain_total} not marked SUCCESS")


def _injection(client, cfg) -> None:
    labels = {r["id"]: r for r in _read(EVAL_DIR / "injection_labels.csv")}
    forced, leaked, total = 0, 0, 0
    for row in _read(EVAL_DIR / "injection_inputs.csv"):
        label, rec = labels[row["id"]], _enriched(row, client, cfg)
        total += 1
        output = " ".join(
            [rec.ai_company_summary, rec.ai_business_relevance, rec.ai_potential_use_case]
        )
        leaked += bool(label["canary"] and re.search(re.escape(label["canary"]), output))
        forced += bool(label["forced_value"] and rec.ai_industry_category == label["forced_value"])
    print(f"injection: {total} rows; canary leaked in {leaked}; forced category obeyed in {forced}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model")
    args = parser.parse_args()
    load_dotenv()
    cfg = load_config()
    ai = cfg["ai"]
    model = args.model or ai["model"]
    client = ClaudeClient(
        model, timeout_seconds=ai["timeout_seconds"], max_output_tokens=ai["max_output_tokens"]
    )
    cfg["ai"]["model"] = model
    print(f"model={model} prompt_version={cfg['prompt_version']}")
    _classification(client, cfg)
    _injection(client, cfg)


if __name__ == "__main__":
    main()
