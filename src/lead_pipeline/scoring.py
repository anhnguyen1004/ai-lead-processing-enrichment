"""FR-07 Deterministic scoring: rule-based score, band and reasons from config/settings.yaml.

Rule-based only; not a predictive model. AI output never feeds the score.
"""

import re
from typing import Any

from pydantic import BaseModel

from lead_pipeline.models import LeadRecord


class ScoreResult(BaseModel):
    score: int
    band: str
    completeness_pct: int
    missing_factors: list[str]
    reasons: str
    rule_version: str


def _collapse(text: str) -> str:
    return " ".join(text.split()).casefold()


def _factors(record: LeadRecord, icp: dict[str, Any]) -> dict[str, tuple[bool, bool]]:
    """factor -> (evaluable, matched). Not evaluable = input blank or unmappable."""
    industry_key = _collapse(record.industry)
    industry = icp["industry_aliases"].get(industry_key, industry_key)
    title = record.job_title.casefold()
    keywords = icp["job_title_keywords"]
    return {
        "target_industry": (
            bool(industry_key),
            industry.casefold() in [i.casefold() for i in icp["industries"]],
        ),
        "target_company_size": (
            record.company_size_normalized != "UNKNOWN",
            record.company_size_normalized in icp["company_sizes"],
        ),
        "geographic_fit": (
            bool(record.country_normalized),
            record.country_normalized in icp["countries"],
        ),
        "target_role": (
            bool(title.strip()),
            any(re.search(rf"\b{re.escape(k.casefold())}\b", title) for k in keywords),
        ),
    }


def score_record(record: LeadRecord, cfg: dict[str, Any]) -> ScoreResult:
    """Score one record on the fixed 100-point scale (FR-07).

    Points come only from evaluable, matching factors; there is no rescaling. A factor that
    cannot be evaluated earns 0 but is not a negative match and lowers ``completeness_pct``.
    """
    weights = cfg["scoring"]["weights"]
    bands = cfg["scoring"]["bands"]
    factors = _factors(record, cfg["icp"])

    score = sum(weights[f] for f, (evaluable, hit) in factors.items() if evaluable and hit)
    evaluated = sum(weights[f] for f, (evaluable, _) in factors.items() if evaluable)
    completeness = round(100 * evaluated / sum(weights.values()))
    missing = [f for f, (evaluable, _) in factors.items() if not evaluable]

    band = next(
        (name.upper() for name, low in sorted(bands.items(), key=lambda b: -b[1]) if score >= low),
        "",
    )
    parts = []
    for name, (evaluable, hit) in factors.items():
        if not evaluable:
            parts.append(f"{name}: not evaluable (0/{weights[name]})")
        elif hit:
            parts.append(f"{name}: match ({weights[name]}/{weights[name]})")
        else:
            parts.append(f"{name}: no match (0/{weights[name]})")
    if missing:
        parts.append(f"INCOMPLETE: {completeness}% of weight evaluated")
    return ScoreResult(
        score=score,
        band=band,
        completeness_pct=completeness,
        missing_factors=missing,
        reasons="; ".join(parts),
        rule_version=cfg["rule_version"],
    )
