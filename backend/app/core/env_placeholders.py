"""Treat unsubstituted ``$(IDENTIFIER)`` placeholders and empty env values as absent.

A value that is wholly ``$(IDENTIFIER)`` (optional surrounding whitespace) or an
empty/whitespace string is treated as **absent**. Legitimate values may contain
``$``; only a string that is exactly that placeholder form counts.

Regex (anchored, after strip)::

    ^\\$\\([A-Z][A-Z0-9_]*\\)$

Every absent optional setting logs a WARNING naming the variable and is recorded
for the authenticated diagnostics surface. Required settings with no usable
default refuse process start.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)

# Wholly unsubstituted ``$(NAME)`` token. Not a substring match.
AZURE_PLACEHOLDER_RE = re.compile(r"^\$\([A-Z][A-Z0-9_]*\)$")

# Settings field names where a missing/placeholder value must refuse boot.
# Falling back to an insecure or local default would hide an unsubstituted placeholder.
REQUIRED_SETTINGS_REFUSE_ABSENT: frozenset[str] = frozenset(
    {
        "secret_key",
        "database_url",
    }
)


class MissingLibraryVariableError(ValueError):
    """Raised when a required setting is empty or an unsubstituted ``$(NAME)``."""

    def __init__(self, names: list[str]):
        self.names = sorted(set(names))
        joined = ", ".join(self.names)
        super().__init__(
            f"Refusing to start: environment variable missing or unsubstituted for: "
            f"{joined}. Set a real value in the environment before deploying."
        )


@dataclass(frozen=True)
class PlaceholderFallback:
    """One setting that fell back to its Settings default after an absent env."""

    name: str
    raw: str
    reason: str


_FALLBACKS: list[PlaceholderFallback] = []


def reset_placeholder_fallbacks_for_tests() -> None:
    _FALLBACKS.clear()


def get_placeholder_fallbacks() -> list[PlaceholderFallback]:
    return list(_FALLBACKS)


def placeholder_fallbacks_as_dicts() -> list[dict[str, str]]:
    return [
        {"name": f.name, "raw": f.raw, "reason": f.reason} for f in _FALLBACKS
    ]


def is_absent_env_token(raw: Any) -> bool:
    """True when ``raw`` should be treated as unset (empty or ``$(NAME)``)."""
    if raw is None:
        return True
    if not isinstance(raw, str):
        return False
    trimmed = raw.strip()
    if not trimmed:
        return True
    return AZURE_PLACEHOLDER_RE.match(trimmed) is not None


def read_env_value(raw: str | None) -> str | None:
    """Treat empty, whitespace, and Azure ``$(VAR)`` placeholders as unset."""
    if is_absent_env_token(raw):
        return None
    assert isinstance(raw, str)
    return raw.strip()


def _record_fallback(field_name: str, raw: Any) -> None:
    env_name = field_name.upper()
    if isinstance(raw, str) and AZURE_PLACEHOLDER_RE.match(raw.strip()):
        reason = "unsubstituted_azure_placeholder"
        raw_s = raw.strip()
        shown = raw_s
    else:
        reason = "empty_or_whitespace"
        raw_s = ""
        shown = "(empty)"
    log.warning(
        "Environment variable %s is absent (%s: %s); applying Settings default",
        env_name,
        reason,
        shown,
    )
    _FALLBACKS.append(PlaceholderFallback(name=env_name, raw=raw_s, reason=reason))


def strip_absent_env_tokens(
    data: dict[str, Any],
    *,
    field_names: set[str],
    required_refuse: frozenset[str] = REQUIRED_SETTINGS_REFUSE_ABSENT,
) -> dict[str, Any]:
    """Drop absent tokens so field defaults apply; refuse required absents.

    Keys may be field names (snake_case) or env-style names (UPPER_SNAKE).
    """
    by_upper = {name.upper(): name for name in field_names}
    out: dict[str, Any] = {}
    missing_required: list[str] = []

    for key, value in data.items():
        key_s = str(key)
        field_name = by_upper.get(key_s.upper())
        if field_name is None:
            out[key] = value
            continue
        if not is_absent_env_token(value):
            out[field_name] = value
            continue
        if field_name in required_refuse:
            missing_required.append(field_name.upper())
            continue
        _record_fallback(field_name, value)
        # Omit key → Pydantic applies the field default.

    if missing_required:
        raise MissingLibraryVariableError(missing_required)
    return out
