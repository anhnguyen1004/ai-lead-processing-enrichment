# NovaGrowth Lead Processing (portfolio project)

AI-assisted lead cleaning, deduplication, scoring and enrichment. This is a **self-initiated portfolio project that uses only synthetic data**.
The requirements are in [`docs/brd.md`](docs/brd.md).

## Setup (Windows)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env   # then fill in values
pytest
```

## Working with Claude Code
Run `claude` in this folder. It reads `CLAUDE.md` automatically.
- Plan each task first (Shift+Tab switches to plan mode), one FR at a time:
  *"Implement FR-02 mapping per docs/brd.md, with tests for AT-14."*
- Analysis prompts:
  *"Generate 120 synthetic leads into data/input/leads.csv following BRD §14 distribution."*
  *"Create notebooks/data_quality_report.ipynb summarizing validation results."*
- Run `/code-review` before committing, and use `/memory` to view or edit what Claude remembers.

## Progress (BRD §18 Definition of Done)
- [ ] Synthetic dataset (≥100 records)
- [ ] Input mapping & validation
- [ ] Normalization (tested)
- [ ] Duplicate detection (tested)
- [ ] Deterministic scoring (explained)
- [ ] AI enrichment with validated output / safe failure
- [ ] AI evaluation on labeled sample
- [ ] Review queue visible
- [ ] Output generated
- [ ] Safe reruns tested
- [ ] Failure & recovery tested
- [ ] Logging traces runs/records
- [ ] Performance/cost measured
- [ ] Case study & visuals
