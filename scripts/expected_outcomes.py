"""Independent oracle for the expected_* label columns (see docs/decisions.md).

Written from the decided rules, not from pipeline code, so the pipeline and the labels can
disagree and expose a bug or an unclear rule. Pure functions over one record's raw values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$")
HOST_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")


def _collapse(text: str) -> str:
    return " ".join(text.split()).casefold()


@dataclass
class Outcome:
    validation: str  # VALID | REVIEW | INVALID
    errors: list[str] = field(default_factory=list)  # fields with errors
    email_norm: str = ""
    website_norm: str = ""
    country_norm: str = ""
    size_norm: str = ""


def normalize_website(raw: str) -> str | None:
    """Lowercase host only; None if unusable. Never adds or upgrades a scheme."""
    s = raw.strip()
    if not s or any(ch.isspace() for ch in s):
        return None
    s = re.sub(r"^https?://", "", s, flags=re.IGNORECASE)
    host = re.split(r"[/?#]", s, maxsplit=1)[0].lower().removeprefix("www.")
    return host if HOST_RE.match(host) else None


def normalize_size(raw: str, categories: list[str]) -> str | None:
    """Category string, 'UNKNOWN' for blank, None if unmappable (needs review)."""
    s = raw.strip()
    if not s:
        return "UNKNOWN"
    if s in categories:
        return s
    m = re.match(r"^(\d+)\s*(?:-|–|—|to)\s*(\d+)$", s, flags=re.IGNORECASE)
    if m:
        cand = f"{int(m[1])}-{int(m[2])}"
        return cand if cand in categories else None
    if re.match(r"^\d+$", s):
        n = int(s)
        for cat in categories:
            if (r := re.match(r"^(\d+)-(\d+)$", cat)) and int(r[1]) <= n <= int(r[2]):
                return cat
            if (r := re.match(r"^(\d+)\+$", cat)) and n >= int(r[1]):
                return cat
    return None


def evaluate(values: dict[str, str], cfg: dict) -> Outcome:
    email = values["Email"].strip()
    company = values["Company"].strip()
    errors: list[str] = []
    if not EMAIL_RE.match(email):
        errors.append("email")
    if not company:
        errors.append("company")
    out = Outcome("INVALID" if errors else "VALID", errors, email_norm=email.lower())
    if errors:
        return out
    review: list[str] = []
    if values["Website"].strip():
        w = normalize_website(values["Website"])
        if w is None:
            review.append("website")
        else:
            out.website_norm = w
    if values["Country"].strip():
        c = cfg["country_aliases"].get(_collapse(values["Country"]))
        if c is None:
            review.append("country")
        else:
            out.country_norm = c
    size = normalize_size(values["Company Size"], cfg["company_size_categories"])
    if size is None:
        review.append("company_size")
        size = "UNKNOWN"
    out.size_norm = size
    if review:
        out.validation, out.errors = "REVIEW", review
    return out


def score(values: dict[str, str], out: Outcome, cfg: dict) -> tuple[int, int, str, list[str]]:
    """(points earned, completeness_pct, band, missing factors). Fixed 100-point scale.

    A factor is not evaluable when its input is blank or unmappable; it earns 0 points but is
    not a negative match. A non-blank industry that matches no ICP category is evaluable, 0.
    """
    icp, w = cfg["icp"], cfg["scoring"]["weights"]
    industry = icp["industry_aliases"].get(_collapse(values["Industry"]), values["Industry"])
    industries = [i.casefold() for i in icp["industries"]]
    title = values["Job Title"].casefold()
    factors = {  # factor -> (evaluable, matched)
        "target_industry": (
            bool(values["Industry"].strip()),
            industry.strip().casefold() in industries,
        ),
        "target_company_size": (out.size_norm != "UNKNOWN", out.size_norm in icp["company_sizes"]),
        "geographic_fit": (bool(out.country_norm), out.country_norm in icp["countries"]),
        "target_role": (
            bool(values["Job Title"].strip()),
            any(re.search(rf"\b{re.escape(k)}\b", title) for k in icp["job_title_keywords"]),
        ),
    }
    earned = sum(w[f] for f, (ev, hit) in factors.items() if ev and hit)
    evaluated = sum(w[f] for f, (ev, _) in factors.items() if ev)
    bands = cfg["scoring"]["bands"]
    band = "HIGH" if earned >= bands["high"] else "MEDIUM" if earned >= bands["medium"] else "LOW"
    missing = [f for f, (ev, _) in factors.items() if not ev]
    return earned, round(100 * evaluated / sum(w.values())), band, missing


def match_keys(values: dict[str, str]) -> tuple[str, tuple[str, str, str]]:
    """(normalized email, normalized first+last+company key) used for duplicate grouping."""
    name_key = (
        _collapse(values["First Name"]),
        _collapse(values["Last Name"]),
        _collapse(values["Company"]),
    )
    return values["Email"].strip().lower(), name_key


def duplicate_statuses(
    rows: list[dict[str, str]], outcomes: list[Outcome]
) -> list[tuple[str, int | None]]:
    """Per row: (status, duplicate_of 1-based row). Earliest valid record is the primary.

    INVALID rows are NOT_CHECKED. Exact normalized-email matches after the primary are
    DUPLICATE; remaining records sharing first+last+company are POSSIBLE_DUPLICATE (the later
    one is flagged, pointing at the earliest). Nothing is merged.
    """
    result: list[tuple[str, int | None]] = [("UNIQUE", None)] * len(rows)
    first_by_email: dict[str, int] = {}
    for i, (vals, o) in enumerate(zip(rows, outcomes, strict=True)):
        if o.validation == "INVALID":
            result[i] = ("NOT_CHECKED", None)
            continue
        email, _ = match_keys(vals)
        if email in first_by_email:
            result[i] = ("DUPLICATE", first_by_email[email] + 1)
        else:
            first_by_email[email] = i
    first_by_name: dict[tuple[str, str, str], int] = {}
    for i, vals in enumerate(rows):
        if result[i][0] != "UNIQUE":
            continue
        _, key = match_keys(vals)
        if not (key[0] or key[1]):
            continue  # no person name to match on
        if key in first_by_name:
            result[i] = ("POSSIBLE_DUPLICATE", first_by_name[key] + 1)
        else:
            first_by_name[key] = i
    return result


def processing_status(o: Outcome, dup: str) -> str:
    if o.validation == "INVALID":
        return "INVALID"
    if dup == "DUPLICATE":
        return "DUPLICATE"
    if dup == "POSSIBLE_DUPLICATE" or o.validation == "REVIEW":
        return "REVIEW_REQUIRED"
    return "PROCESSED"
