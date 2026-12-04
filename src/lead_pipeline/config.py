"""Config loading and validation (FR-17 groundwork): settings.yaml + field_aliases.yaml."""

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SCORING_FACTORS = ("target_industry", "target_company_size", "geographic_fit", "target_role")


class ConfigError(ValueError):
    pass


def load_config(
    settings_path: Path | None = None, aliases_path: Path | None = None
) -> dict[str, Any]:
    """Load and validate pipeline config.

    Args:
        settings_path: Defaults to ``config/settings.yaml``.
        aliases_path: Defaults to ``config/field_aliases.yaml``.

    Returns:
        The settings dict with the alias table under ``field_aliases``.

    Raises:
        ConfigError: If a file is unreadable or the rules are inconsistent.
    """
    settings_path = settings_path or REPO_ROOT / "config" / "settings.yaml"
    aliases_path = aliases_path or REPO_ROOT / "config" / "field_aliases.yaml"
    try:
        cfg = yaml.safe_load(settings_path.read_text(encoding="utf-8"))
        cfg["field_aliases"] = yaml.safe_load(aliases_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"cannot load config: {exc}") from exc
    validate_config(cfg)
    return cfg


def validate_config(cfg: dict[str, Any]) -> None:
    """Check cross-field consistency of a config dict.

    Raises:
        ConfigError: With a message naming the offending setting.
    """
    weights = cfg["scoring"]["weights"]
    if set(weights) != set(SCORING_FACTORS):
        raise ConfigError(f"scoring.weights must define exactly {sorted(SCORING_FACTORS)}")
    if sum(weights.values()) != 100:
        raise ConfigError(f"scoring.weights must sum to 100, got {sum(weights.values())}")
    bands = cfg["scoring"]["bands"]
    if not bands["high"] >= bands["medium"] >= bands["low"]:
        raise ConfigError("scoring.bands must satisfy high >= medium >= low")
    unknown = set(cfg["required_fields"]) - set(cfg["field_aliases"])
    if unknown:
        raise ConfigError(f"required_fields not in field_aliases: {sorted(unknown)}")
    categories = cfg["ai"]["industry_categories"]
    if "Other" not in categories:
        raise ConfigError("ai.industry_categories must include 'Other' for abstention")
    if cfg["ai"]["call_interval_seconds"] < 0:
        raise ConfigError("ai.call_interval_seconds must not be negative")
    if cfg["ai"]["rate_limit_trip_after"] < 1:
        raise ConfigError("ai.rate_limit_trip_after must be at least 1")
