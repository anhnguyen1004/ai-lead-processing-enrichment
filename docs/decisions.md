# Decisions & discovery log

Record answers to BRD §17 discovery questions and any scope changes here.
Format: date — decision — reason — affected FR/AT.

## Decisions
- 2026-11-28 — Python + venv/pip, CSV I/O first, LLM provider TBD (stub client) — keep Phase 1 small — FR-01, FR-08, FR-11
- 2026-11-28 — Synthetic inputs come from a seeded script (`scripts/generate_test_data.py`) with a labels file. Domains use the `.example` TLD — reproducible data, each row traceable to an AT scenario, no real data — FR-01..07, AT-01..09/12/14..17
- 2026-11-28 — `lead_id` is derived from source file + row position, never from email, so duplicates keep distinct IDs and a corrected email does not change the ID. Corrections link to the original through an explicit mapping, not free text — keeps upserts and AT-16 traceability sound — FR-03, FR-11, AT-15/16
- 2026-11-28 — Overall `processing_status` stays at the five FR-12 values (PROCESSED, REVIEW_REQUIRED, INVALID, DUPLICATE, FAILED). Detail lives in the sub-status fields `validation_status`, `duplicate_status`, `ai_status`, `review_status` — the BRD output schema already has them; "processed with review" is REVIEW_REQUIRED — FR-12
- 2026-11-28 — Duplicate primary = the earliest valid record in a group sharing a normalized email (input order; a record seen in an earlier run stays primary). Later members get DUPLICATE with `duplicate_of`. Nothing is merged or deleted; consolidating richer data from duplicates into the primary is a separate future feature — deterministic reruns, and merging is out of Phase 1 scope — FR-06, AT-05/15
- 2026-11-28 — INVALID records (blank or malformed email) short-circuit: no duplicate check, scoring or enrichment. A blank-email row that shares name+company with another row is just INVALID, so no AT-06 label. Dup-by-name/company before email enrichment is deferred until email enrichment exists — the workflow is email-based, little value now — FR-04, FR-06, AT-02/06
- 2026-11-28 — AI enrichment is in scope (FR-08) but stays in separate fields. AI values never fill input fields or feed deterministic scoring — AI never overrides validation — FR-08, FR-07
- 2026-11-28 — Required fields are `email` and `company_name` (matches `required_fields` in `config/settings.yaml`, no config change). A blank, whitespace-only or malformed email, or a blank company, makes the record INVALID with a field-level error. All other fields are optional: blank is allowed; present but unparseable (e.g. country `Atlantis`, size `huge`, website `n/a`) means REVIEW_REQUIRED with a field error — company is needed for scoring context and name+company duplicate matching — FR-04, AT-02/07
- 2026-11-28 — Missing or unmappable scoring inputs are not a negative ICP match. Scoring records `score_completeness` and the list of missing factors in `score_reasons`, instead of adding a new band; the score reflects only the available data (not a 0 mistaken for "disqualified") — keeps unknown distinct from disqualified without changing the high/medium/low bands — FR-07, AT-09

## Skills backlog (create only when the trigger happens)
- `ai-prompt-change`: when starting FR-08. Bump `prompt_version`, update the schema, re-run the labeled eval, record the results.
- `analysis-report`: after the first notebook. Shared shape for the data-quality, AI-eval and perf/cost reports (measured results, not targets).
- `synthetic-data`: only if test data gets regenerated more than once. The BRD §14 distribution, mapped to AT scenarios.

## Open questions
- ICP definition (industries, sizes, geos, roles) — FR-07
- Google Sheets vs CSV for demo output — FR-11
