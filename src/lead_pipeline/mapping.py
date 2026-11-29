"""FR-02 Canonical field mapping: source column aliases -> canonical schema."""

from dataclasses import dataclass, field

from lead_pipeline.config import ConfigError


def header_key(name: str) -> str:
    """Comparison key for a header: BOM-free, trimmed, whitespace-collapsed, casefolded."""
    return " ".join(name.replace("﻿", "").split()).casefold()


def build_alias_lookup(aliases: dict[str, list[str]]) -> dict[str, str]:
    """Invert the alias table; an alias claimed by two fields is a config error."""
    lookup: dict[str, str] = {}
    for canonical, names in aliases.items():
        for name in [canonical, *names]:
            key = header_key(name)
            if lookup.setdefault(key, canonical) != canonical:
                raise ConfigError(f"alias '{name}' maps to both {lookup[key]} and {canonical}")
    return lookup


@dataclass
class MappingResult:
    column_to_field: dict[int, str]
    unknown_columns: list[str] = field(default_factory=list)  # kept as extra_fields, not mapped
    duplicate_columns: list[str] = field(default_factory=list)  # later columns for a taken field
    missing_required: list[str] = field(default_factory=list)
    missing_optional: list[str] = field(default_factory=list)


def map_columns(
    header: list[str], aliases: dict[str, list[str]], required: list[str]
) -> MappingResult:
    """Map header columns to canonical fields. Unknown columns are reported, never guessed.

    If two columns map to the same field the first wins and the other is reported.
    """
    lookup = build_alias_lookup(aliases)
    result = MappingResult(column_to_field={})
    taken: set[str] = set()
    for index, name in enumerate(header):
        canonical = lookup.get(header_key(name))
        if canonical is None:
            result.unknown_columns.append(name)
        elif canonical in taken:
            result.duplicate_columns.append(name)
        else:
            taken.add(canonical)
            result.column_to_field[index] = canonical
    result.missing_required = [f for f in required if f not in taken]
    result.missing_optional = [f for f in aliases if f not in taken and f not in required]
    return result


def apply_mapping(
    values: list[str], header: list[str], mapping: MappingResult, canonical_fields: list[str]
) -> tuple[dict[str, str], dict[str, str]]:
    """Split one row into (canonical fields, extra fields). Absent fields become ''."""
    canonical = dict.fromkeys(canonical_fields, "")
    extras: dict[str, str] = {}
    for index, value in enumerate(values):
        if index in mapping.column_to_field:
            canonical[mapping.column_to_field[index]] = value
        else:
            extras[header[index].strip()] = value
    return canonical, extras
