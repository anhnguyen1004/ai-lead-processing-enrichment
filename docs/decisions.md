# Decisions & discovery log

Record answers to BRD §17 discovery questions and any scope changes here.
Format: date — decision — reason — affected FR/AT.

## Decisions
- 2026-11-28 — Python + venv/pip, CSV I/O first, LLM provider TBD (stub client) — keep Phase 1 small — FR-01, FR-08, FR-11
- 2026-11-28 — Synthetic inputs come from a seeded script (`scripts/generate_test_data.py`) with a labels file. Domains use the `.example` TLD — reproducible data, each row traceable to an AT scenario, no real data — FR-01..07, AT-01..09/12/14..17

## Skills backlog (create only when the trigger happens)
- `ai-prompt-change`: when starting FR-08. Bump `prompt_version`, update the schema, re-run the labeled eval, record the results.
- `analysis-report`: after the first notebook. Shared shape for the data-quality, AI-eval and perf/cost reports (measured results, not targets).
- `synthetic-data`: only if test data gets regenerated more than once. The BRD §14 distribution, mapped to AT scenarios.

## Open questions
- Required fields policy (email required? company required?) — FR-04
- ICP definition (industries, sizes, geos, roles) — FR-07
- Google Sheets vs CSV for demo output — FR-11
