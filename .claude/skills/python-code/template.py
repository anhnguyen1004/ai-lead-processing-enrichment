"""FR-XX <Stage name>: one-line purpose.

PLACEHOLDER template for a pipeline-stage module. Copy the shape, not the names.
"""

from pydantic import BaseModel


class StageResult(BaseModel):
    """Outcome for one record from this stage."""

    lead_id: str
    ok: bool
    errors: list[str] = []
    reasons: list[str] = []


def run_stage(record: dict[str, str], config: dict) -> StageResult:
    """Apply this stage's rules to one record (FR-XX).

    Pure and deterministic: no I/O, same input + config gives the same result.
    Data problems are returned as errors/reasons, not raised.

    Args:
        record: Canonical record fields, including ``lead_id``.
        config: Parsed ``config/settings.yaml``.

    Returns:
        StageResult with ok flag, field-level errors, and explanation reasons.
    """
    # TODO: implement rule logic driven by `config`
    return StageResult(lead_id=record["lead_id"], ok=True)
