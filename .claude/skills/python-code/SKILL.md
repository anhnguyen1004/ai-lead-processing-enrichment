---
name: python-code
description: Python conventions for this repo — code quality, error handling, testing, venv/pip environment, verification. Use when writing, reviewing, or modifying Python in src/lead_pipeline/ or tests/, implementing a pipeline stage (FR-xx), adding tests (AT-xx), or creating/updating Jupyter notebooks in notebooks/.
---

# Python development (lead_pipeline)

Project rules in `CLAUDE.md` take precedence over this skill.

## Workflow
1. Inspect the existing structure and conventions. Find the FR-xx/AT-xx IDs in `docs/brd.md` that cover the task, read the target module in `src/lead_pipeline/` and the settings it uses in `config/`.
2. Understand the requirements before changing anything. Check `docs/decisions.md` for open questions and ask the user rather than guessing.
3. For non-trivial tasks, propose a simple plan first.
4. Implement incrementally and write or update tests alongside.
5. Run verification (see below).
6. Review the diff for unintended changes.
7. Summarize changes, tests, and outstanding issues. Update `docs/processing-rules.md` when a rule changed.

## Code quality
- **Simple over clever.** Prefer readability and maintainability, and solve the common case first.
- **No over-engineering.** Don't add abstractions, classes, interfaces, or dependencies without a clear requirement. Prefer composition over inheritance.
- **DRY**, but not at the cost of clarity.
- **Pure functions for business rules**: input goes in, a result comes out, with no I/O and no globals. File, Sheets, and API access stays in `ingest.py`, `output.py`, and `ai_client.py`.
- Load rule values (weights, categories, aliases) from `config/*.yaml`, never hard-code them.
- Use `pydantic` models for record and AI-output schemas.
- Respect the existing architecture: one module per pipeline stage (see `CLAUDE.md`).

### Style and documentation
- Type hints on all functions. Use snake_case for variables, functions, and modules.
- Write Google-style docstrings for public functions, classes, and modules, and cite the FR (e.g. `"""Normalize email (FR-05). ..."""`).
- Keep functions focused and small.
- Keep existing comments and update them when needed. Don't write comments that only restate the code.

## Error handling
- Catch specific exceptions, never a bare `except`.
- Validate inputs at boundaries: ingest, config loading, and AI responses.
- Never suppress errors silently, and don't convert them to `None` or ambiguous results unless that's explicitly intended.
- Raise actionable errors that say which record, field, and reason.
- **Separate business outcomes from technical failures:**
  - Expected data problems (invalid email, missing field, possible duplicate) are *results*. Record them on the record as `INVALID`, `REVIEW_REQUIRED`, or `DUPLICATE` with reasons. Don't raise for them.
  - Technical failures (API timeout, rate limit, auth, malformed AI output, unexpected data shape) are *exceptions*. Categorize them, retry only transient ones within the configured limit, and then mark the record `FAILED` (FR-14).
  - One bad record must not stop the batch.
- Keep secrets and unnecessary PII out of logs and error messages (FR-15).
- TODO: define the exception hierarchy (e.g. `PipelineError` → `TransientError`, `PermanentError`)
- TODO: logging pattern (structured fields: run_id, lead_id, stage, status, error_category, retry_count)

## Efficiency
- Prefer readable code over premature optimization. Use comprehensions where they help readability.
- Use context managers for files and other resources.
- Avoid unnecessary dependencies, network calls, and file operations. Skip AI calls when enrichment is disabled or not needed (NFR-06).

## Testing
- Use pytest, with tests in `tests/test_<module>.py`. Name each test after its scenario where possible, e.g. `test_at05_same_email_is_duplicate`.
- Write or update tests for every new or changed behavior. Prefer test-first for rule logic.
- Test expected behavior, edge and boundary cases, failure cases, and the AT-xx scenarios the BRD lists for the FR.
- Never call a real API in tests. Use `StubAIClient` instead.
- Never weaken or remove assertions just to make tests pass.
- TODO: shared fixtures in `tests/conftest.py` (sample records, test config)

## Environment (venv + pip only)
- Use the project's `.venv`. Don't recreate it, switch to uv/Poetry/Conda, or migrate package managers without explicit approval.
- Dependencies live in `requirements.txt` (runtime) and `requirements-dev.txt` (dev tools). `pyproject.toml` holds only tool config; don't add a second dependency list there.
- Always use `python -m pip`. Never install globally.
- After installing a package, add it to the right requirements file.

```powershell
.\.venv\Scripts\Activate.ps1                       # activate (PowerShell)
python -m pip install -r requirements-dev.txt      # install
python -m pip install <package>                    # add a dependency, then update requirements*.txt
```
From the Bash tool without activating, call `.venv/Scripts/python -m ...` directly.

## Verification (before declaring done)
```powershell
python -m pytest -q
python -m ruff check .
python -m ruff format .
```
- Type checking (Pyright) is **not configured** in this project yet, so don't run it or add it without a reason.
- Report the commands you ran and their results, and say plainly which checks you didn't run. Never claim code or tests ran when they didn't.

## Template
See [template.py](template.py) for the shape of a pipeline-stage module.
