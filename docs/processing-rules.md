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
- Failure categories (`ai_error`): `invalid_json`, `schema_invalid`, `invalid_category`, and for call failures `rate_limit:<ExceptionClass>` (429), `timeout:<ExceptionClass>` or `call_error:<ExceptionClass>`. Up to `ai.max_retries` retries (1 + 2 attempts by default), no backoff; authentication errors (401/403) are not retried. After that `ai_status = FAILED` and all `ai_*` content fields stay blank. Raw model or provider text is never stored or logged.
- Valid output is `UNCERTAIN` (kept, `ai_error` = reason, treat as unverified) when, in order: notes shorter than `ai.min_notes_chars` with no source industry (`sparse_input`); category `Other` (`other_category`); confidence `low` (`low_confidence`); the summary, relevance or use case claims the company is verified/confirmed (`verification_claim`; "not verified" is allowed). Otherwise `SUCCESS`. A high model confidence alone never beats these checks.
- Throttle (FR-14): call starts, retries included, are at least `ai.call_interval_seconds` apart (5; 0 turns it off).
- Circuit breaker (FR-14): opens on the first authentication error, or after `ai.rate_limit_trip_after` (3) consecutive calling records end in `rate_limit`; any other outcome resets the count. Once open it stays open for the run, with no waiting. Records still needing a call get `SKIPPED` / `circuit_open` (including the one that hit the authentication error) and are called by the next run; a blocked retry keeps its earlier failure and `retry_count`. Deterministic stages and reuse of earlier AI results continue. `run_summary.json` reports `circuit_breaker` (`open`, `reason`, `records_blocked`). Skipped records are not in the review queue.
- `ai_*` fields are separate from facts: AI never changes input fields, validation, duplicate status, score or `processing_status`.
- `BatchResult.ai_calls` counts model attempts (NFR-06). `ai_model` and `ai_prompt_version` are stored per record.
- Evaluation: `scripts/run_ai_eval.py` runs `data/eval` against the real API (manual, costs money). No results are recorded yet.

## Review queue (FR-10)
`review_status` is separate from `processing_status`; `review_reasons` lists category and field names only, never values.
- `DATA_REVIEW`: processing FAILED (safe error summary), validation REVIEW (one reason per field error, e.g. `country: unsupported country`), or POSSIBLE_DUPLICATE (`possible_duplicate_of: <lead_id>`).
- `AI_CHECK`: no data problem, but `ai_status` is UNCERTAIN or FAILED (`ai_uncertain: low_confidence`). `processing_status` is not changed by AI outcomes. If a record has both, it is `DATA_REVIEW` with data reasons first, then AI reasons.
- `NOT_REQUIRED`: everything else, including INVALID and DUPLICATE, which are found by `processing_status`, not queued.
- Correction and reprocessing workflow: not yet defined. An AI_CHECK reason shows `(retry runs: n)` once retries were spent.

## Output and reruns (FR-11, FR-13)
Run: `python -m lead_pipeline [--input FILE] [--output-dir DIR] [--retry-failed]`. Files in `data/output/` (git-ignored):
- `processed_leads.csv`: one row per `lead_id`, columns in `OUTPUT_COLUMNS` (`output.py`). The BRD column list plus `source_file`, `row_number`, `job_title`, `company_size_normalized`, `score_completeness_pct`, `review_reasons` and the AI audit fields (`ai_error`, `ai_confidence`, `ai_limitations`, `ai_model`, `ai_attempts`, `ai_input_hash`, `retry_count`). `validation_errors` and `review_reasons` are joined with `; `. A blank `score` means not scored.
- `review_queue.csv`: the rows with `review_status` DATA_REVIEW or AI_CHECK, rebuilt from the full output on every run.
- `quarantine.csv`: ragged input rows (no `lead_id`), replaced per source file.
- `run_summary.json`: counts of this run (statuses, AI calls, rows inserted, updated and kept from other runs).

Upsert: rows are replaced by `lead_id`, new ones added, rows from other runs kept. Writes go to a temp file and are renamed, so a failed write leaves the previous file. The input file is only read. Cells that begin with `=`, `+`, `-` or `@` get a leading `'` so Excel cannot run them as formulas; the output is for viewing, and the input still holds the exact original.

Reruns: deterministic stages are recomputed every run, so a rule change (`rule_version`) rewrites the rows of the batch; rows of other files are not touched. The AI result of a previous run is reused only when `ai_input_hash` matches (model, `prompt_version` and the prompt built from the record are unchanged) and its status was SUCCESS or UNCERTAIN. A changed input or prompt version calls the model again and resets `retry_count`. A previous FAILED result is kept as is, and is called again only with `--retry-failed` while `retry_count < ai.max_retry_runs` (3); each such run adds 1. With no AI client (AI disabled) nothing is called, so the previous failure and `retry_count` stay unchanged. Reordering or deleting rows in a source file changes row-based `lead_ids`; append rows instead. Duplicate detection looks inside one batch only, so a lead repeated across two files is not flagged yet.

## Logging (FR-15) — `run_log.py`
- Each run creates `logs/<input file stem>/<run_id>/` (`io.log_path`; git-ignored). `run_id` is the UTC start time plus a random suffix. Earlier run folders are never overwritten; cleanup is manual. Files sharing a name share a log folder, as they already share `lead_id`s.
- `records.jsonl`: one JSON object per line with `timestamp`, `level`, `run_id`, `input_file`, `stage`, `status` and, where relevant, `lead_id`, `row_number`, `error_category`, `duplicate_of`, `action`, `attempts`, `retry_count`, `review_status`. Stages: `run`, `ingest` (quarantined rows), `prepare` (failures), `validate`, `dedupe`, `score`, `ai_attempt` (failed attempts), `enrich`, `circuit_breaker`, `result`. INVALID records have no `dedupe`, `score` or `enrich` line; unscored records have no `score` or `enrich` line. `enrich.action` is `called`, `reused`, `blocked` or `skipped`.
- `summary.json`: `run_status`, `input_sha256`, start and finish times, `outcomes` (every record in exactly one; PROCESSED only counted), `review` (DATA_REVIEW, AI_CHECK), `ai` (calls, statuses, circuit breaker), `quarantined`, `blank_rows`. A run that fails (e.g. a rejected file) gets `run_status: FAILED` and `failure_reason`.
- Never logged: field values, prompts, model replies, raw exception messages, full input paths. File names are logged, so they must not contain personal data.
- The terminal shows warnings and errors through Python `logging`; the run summary is printed on success. Input and config errors print a short `error: ...` message and exit with code 1; unexpected errors keep their traceback.
- `processed_leads.csv.run_id` is the latest run that wrote the row. `data/output/run_summary.json` holds the latest run's counts only.
