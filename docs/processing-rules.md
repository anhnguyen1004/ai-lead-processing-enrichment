# Processing rules

Living spec of implemented rules. Update alongside code; each section cites its FR.

## Ingestion (FR-01) — `ingest.py`
- CSV read as UTF-8 (BOM tolerated); all values stay strings.
- Row numbers are 1-based data rows (header excluded).
- Every data row is exactly one of: processed record, counted blank row, or quarantined row.
  - Fully blank rows are skipped but counted (`blank_rows`).
  - Rows whose field count differs from the header are quarantined with row number + reason (never padded or dropped).
- File-level errors (unreadable, empty, no header, missing required column) raise `IngestError`; the whole file is rejected.
- Google Sheets input: not implemented (CSV first).

## Field mapping (FR-02) — `mapping.py`, `config/field_aliases.yaml`
- Header match is case-insensitive, trimmed, whitespace-collapsed, BOM-free; the canonical name is also an alias.
- Unknown columns are reported (`unknown_columns`) and kept per record in `extra_fields`; they are never treated as canonical fields.
- Two columns mapping to one field: first wins, the other is reported (`duplicate_columns`).
- An alias claimed by two fields is a config error.
- Missing required column (`email`, `company_name`) = file-level error; missing optional columns become blank.

### Normalized schema (`LeadRecord`, `models.py`)
Text: `first_name, last_name, company_name, job_title, industry, source` (whitespace-collapsed), `notes` (unchanged, untrusted).
Original + normalized pairs: `email_*`, `website_*`, `country_*`, `company_size_*`.
Results: `validation_status/errors`, `duplicate_status/of`, `score, score_band, score_completeness_pct, score_reasons, missing_factors, rule_version`, `processing_status`, `error_message`.

## Stable IDs (FR-03) — `ids.py`
`lead_id = "L-" + sha1("<source file name>:<row number>")[:12]`. Never derived from email. Collision within a batch raises `IdCollisionError` (not silently re-issued).

## Validation (FR-04) — `validate.py`
- INVALID: `email` or `company_name` blank/whitespace, or email fails a pragmatic format check (`x@y.tld`). No deliverability claim is made.
- REVIEW: website, country or company size present but cannot be normalized. Blank optional fields are fine.
- INVALID short-circuits: only `email_normalized` is filled; website/country/size normalized values stay blank.
- Errors list `{field, reason}`.

## Normalization (FR-05) — `normalize.py`
- Email: trim + lowercase.
- Website: lowercase host only (scheme, `www.`, path, query dropped; scheme never added or upgraded). Unparseable (spaces, placeholder, broken scheme, port) -> blank + review.
- Country: `country_aliases` in settings; unmapped -> blank + review.
- Company size: category as-is; formatting variants (`11 - 50`, `11 to 50`, en dash) -> category; single number -> bucket; blank -> `UNKNOWN`; ambiguous (`10-50`, `500+`) or free text -> `UNKNOWN` + review.
- Originals are always kept alongside.

## Duplicate detection (FR-06) — `dedupe.py`
- Input order decides the primary; the earliest non-INVALID record stays UNIQUE.
- Same `email_normalized` -> later records `DUPLICATE`, `duplicate_of` = primary `lead_id`.
- Remaining UNIQUE records sharing casefolded first + last name + company -> later one `POSSIBLE_DUPLICATE` (points at earliest). Records with no first and no last name are never name-matched.
- INVALID (and FAILED) records are `NOT_CHECKED`. Nothing is merged or deleted.

## Scoring (FR-07) — `scoring.py`, `config/settings.yaml`
- Four binary factors, weights from config (industry 30, size 25, country 25, role 20; must sum to 100).
- Fixed 100-point scale, no rescaling. A factor is *not evaluable* if its input is blank/unmappable: earns 0, is not a negative match, lowers `score_completeness_pct`, and is listed in `missing_factors`/`score_reasons`.
- Industry: casefolded + `industry_aliases`; a non-blank non-ICP value is evaluable and earns 0.
- Role: whole-word, case-insensitive match on `job_title_keywords`.
- Band: highest configured lower bound <= score (high 70, medium 40, low 0; inclusive).
- Only UNIQUE records are scored (INVALID, DUPLICATE, POSSIBLE_DUPLICATE keep `score = None`). `rule_version` is recorded.
- Rule-based only; not a prediction of conversion.

## Status transitions (FR-12) — `pipeline.derive_status`
INVALID -> `INVALID`; DUPLICATE -> `DUPLICATE`; POSSIBLE_DUPLICATE or validation REVIEW -> `REVIEW_REQUIRED`; otherwise `PROCESSED`. An unexpected exception while preparing/scoring one record -> `FAILED` (batch continues). Retries, logging and persistence: not yet implemented.
