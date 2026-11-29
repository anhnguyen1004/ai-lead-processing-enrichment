"""FR-05 Normalization: deterministic; originals are preserved in separate fields.

Functions return ``None`` when a non-blank value cannot be normalized; the caller (validate)
turns that into a field error. They never guess.
"""

import re

_HOST_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")
_SCHEME_RE = re.compile(r"^https?://", re.IGNORECASE)
_RANGE_RE = re.compile(r"^(\d+)\s*(?:-|–|—|to)\s*(\d+)$", re.IGNORECASE)


def collapse_whitespace(text: str) -> str:
    return " ".join(text.split())


def normalize_email(raw: str) -> str:
    """Trim and lowercase an email. Says nothing about validity or deliverability."""
    return raw.strip().lower()


def normalize_website(raw: str) -> str | None:
    """Lowercase host only: scheme, ``www.``, path, query dropped; scheme never added.

    Returns:
        ``""`` for a blank input, the host, or ``None`` if the value is unparseable.
    """
    text = raw.strip()
    if not text:
        return ""
    if any(ch.isspace() for ch in text):
        return None
    host = re.split(r"[/?#]", _SCHEME_RE.sub("", text), maxsplit=1)[0].lower()
    host = host.removeprefix("www.")
    return host if _HOST_RE.match(host) else None


def normalize_country(raw: str, aliases: dict[str, str]) -> str | None:
    """Map a country through the configured alias map.

    Returns:
        ``""`` for blank, the canonical name, or ``None`` if unmapped.
    """
    key = collapse_whitespace(raw).casefold()
    if not key:
        return ""
    return aliases.get(key)


def normalize_company_size(raw: str, categories: list[str]) -> str | None:
    """Map a size value to a configured category.

    Blank -> ``UNKNOWN``. Formatting variants of a category (``11 - 50``, en dash) and single
    numbers (``50`` -> ``11-50``) map; ambiguous ranges and free text return ``None``.
    """
    text = raw.strip()
    if not text:
        return "UNKNOWN"
    if text in categories:
        return text
    match = _RANGE_RE.match(text)
    if match:
        candidate = f"{int(match[1])}-{int(match[2])}"
        return candidate if candidate in categories else None
    if text.isascii() and text.isdigit():
        number = int(text)
        for category in categories:
            bounds = re.match(r"^(\d+)-(\d+)$", category)
            if bounds and int(bounds[1]) <= number <= int(bounds[2]):
                return category
            open_ended = re.match(r"^(\d+)\+$", category)
            if open_ended and number >= int(open_ended[1]):
                return category
    return None
