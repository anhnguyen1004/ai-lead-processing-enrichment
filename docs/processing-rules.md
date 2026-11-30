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

## AI enrichment (FR-08) and output validation (FR-09) — `enrich.py`, `ai_client.py`
- Optional: off unless `ai.enabled` or `ENABLE_AI_ENRICHMENT` is true. Provider and model are config (`ai.provider`, `ai.model`; default Anthropic, `claude-haiku-5-5`). Key comes from `ANTHROPIC_API_KEY`.
- Only scored records (UNIQUE, not INVALID/FAILED) are enriched. Others get `ai_status = SKIPPED` with `ai_error` = `not_scored`; with AI off, `disabled`.
- Sent to the model: company name, normalized website, source industry, country, company size and notes (cut at `ai.max_notes_chars`). Names, emails and job titles are never sent. Data-block markers are stripped from every field; the prompt tells the model the block is untrusted.
- No notes and no source industry: model not called, `SKIPPED` / `insufficient_input`.
- Output must be one JSON object with exactly: `industry_category` (closed list `ai.industry_categories`), `company_summary`, `business_relevance`, `potential_use_case`, `confidence` (low/medium/high), `limitations`. Text fields are length-capped; extra keys are rejected. Fenced JSON is tolerated.
- Failure categories (`ai_error`): `invalid_json`, `schema_invalid`, `invalid_category`, `call_error:<ExceptionClass>`. Up to `ai.max_retries` retries (1 + 2 attempts by default), no backoff. After that `ai_status = FAILED` and all `ai_*` content fields stay blank. Raw model or provider text is never stored or logged.
- Valid output is `UNCERTAIN` (kept, `ai_error` = reason, treat as unverified) when, in order: notes shorter than `ai.min_notes_chars` with no source industry (`sparse_input`); category `Other` (`other_category`); confidence `low` (`low_confidence`); the summary, relevance or use case claims the company is verified/confirmed (`verification_claim`; "not verified" is allowed). Otherwise `SUCCESS`. A high model confidence alone never beats these checks.
- `ai_*` fields are separate from facts: AI never changes input fields, validation, duplicate status, score or `processing_status`.
- `BatchResult.ai_calls` counts model attempts (NFR-06). `ai_model` and `ai_prompt_version` are stored per record.
- Evaluation: `scripts/run_ai_eval.py` runs `data/eval` against the real API (manual, costs money). No results are recorded yet.
