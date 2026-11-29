# CLAUDE.md

## Project
Portfolio project: an AI-assisted lead-processing pipeline for **NovaGrowth**, a fictional B2B agency.
The source of truth for requirements is `docs/brd.md`. Refer to FR-xx (functional requirements) and AT-xx (acceptance tests) by ID.
Scope decisions and open questions go in `docs/decisions.md`. Implemented rules are written up in `docs/processing-rules.md`.

## Layout
- `src/lead_pipeline/`: one module per pipeline stage
  - `ingest` (FR-01) → `mapping` (FR-02) → `validate` (FR-04) → `normalize` (FR-05) → `dedupe` (FR-06)
    → `scoring` (FR-07) → `enrich` (FR-08/09, uses `ai_client`) → `output` (FR-11/13)
  - `pipeline.py`: orchestration, run_id, statuses, retries, logging (FR-12/14/15/16)
  - `ai_client.py`: provider-agnostic `AIClient` Protocol plus `StubAIClient`. The provider isn't chosen yet.
- `config/`: `settings.yaml` (ICP, weights, bands, versions) and `field_aliases.yaml`
- `data/input/`: synthetic CSVs (committed). `data/output/`: generated output (git-ignored)
- `tests/`: pytest. `notebooks/`: analysis (data-quality report, AI eval report)

## Commands (Windows / PowerShell)
```
.\.venv\Scripts\Activate.ps1                    # activate env
python -m pip install -r requirements-dev.txt   # install
python -m pytest                                # run tests
python -m ruff check . ; python -m ruff format . # lint / format
```

## Non-negotiable rules (from the BRD)
- **Synthetic data only.** Never add real personal data.
- **Preserve originals.** Normalized values go in separate fields (`email_original` / `email_normalized`).
- **Deterministic first.** Validation, dedupe and scoring are pure rule-based functions driven by config. AI only adds enrichment and never overrides validation.
- **Never silently drop a record.** Every input ends with a status: PROCESSED, REVIEW_REQUIRED, INVALID, DUPLICATE or FAILED.
- **Idempotent reruns.** Output is keyed by stable `lead_id`, so it is upserted and never duplicated.
- **Never auto-merge** uncertain duplicates. Flag them for review.
- **AI output is untrusted.** Validate it with a pydantic schema, constrain categories, and treat low confidence or malformed output as review or failure. Never present it as verified fact.
- **No secrets in code or logs.** Secrets live in `.env` (see `.env.example`). Keep PII out of logs.
- Retries are bounded. One bad record must not crash the batch.

## Working style
- Work one FR at a time. Plan first, then implement with tests covering the relevant AT-xx scenarios.
- Keep business rules in config and pure functions, separate from I/O and orchestration.
- Keep it simple, because this is a Phase 1 portfolio demo (see BRD §7 out-of-scope).
- When a rule is implemented or changed, update `docs/processing-rules.md`. When scope changes, update `docs/decisions.md`.
- Report measured results only. Never present a BRD target as an achieved result.

## Code Writing Standards
- Write self-documenting code. Prefer descriptive names and clear structure
  over explanatory comments.
- Do not add comments that restate what code, variable names, function names,
  or types already express.
- Avoid narrating implementation steps in comments.
- Comments should explain WHY, constraints, trade-offs, non-obvious behavior,
  business rules, or workarounds — not WHAT the code does.
- Add docstrings only when they provide meaningful information about the
  public API, usage, contracts, side effects, or non-obvious behavior.
- Do not add comments solely to make code appear more complete or educational.
- Keep code concise, readable, and maintainable without sacrificing clarity.
- Do not over-engineer solutions or introduce abstractions that aren't needed.
- Before completing a task, review newly written code and remove unnecessary
  comments, redundant docstrings, and needless complexity.
- Preserve useful existing comments. Do not delete comments that document
  important context or constraints.