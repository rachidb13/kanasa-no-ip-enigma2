"""T013 — input validators for the No-IP plugin.

Pure functions. Free of Enigma2 imports so the module can be unit-tested
on desktop Python 3.12 with no runtime stubs.

Enforces FR-005, FR-006 plus the relevant edge-case rules from spec.md.
"""
from __future__ import annotations

import re

__all__ = [
    "ValidationError",
    "validate_username",
    "validate_password",
    "validate_hostname",
    "parse_hostname_list",
    "validate_hostname_list",
    "clamp_interval",
    "validate_user_agent",
    "MAX_HOSTNAMES",
    "MIN_INTERVAL_MIN",
    "MAX_INTERVAL_MIN",
]

MAX_HOSTNAMES = 50
MIN_INTERVAL_MIN = 1
MAX_INTERVAL_MIN = 1440  # 24 hours

# RFC 1123-ish hostname regex per research.md R-007 (multi-label only).
_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)"
    r"(?!-)[A-Za-z0-9-]{1,63}(?<!-)"
    r"(\.[A-Za-z0-9-]{1,63})+$"
)


class ValidationError(ValueError):
    """Raised when user-supplied input fails a validator."""


# -------------------------------------------------------------- username --
def validate_username(value: str) -> str:
    """Trim and validate a No-IP username/email."""
    if value is None:
        raise ValidationError("Username is required")
    trimmed = value.strip()
    if not trimmed:
        raise ValidationError("Username is required")
    if len(trimmed) > 100:
        raise ValidationError("Username is too long (max 100 characters)")
    return trimmed


# -------------------------------------------------------------- password --
def validate_password(value: str) -> str:
    """Trim outer whitespace; preserve inner whitespace; reject empty."""
    if value is None:
        raise ValidationError("Password is required")
    trimmed = value.strip()
    if not trimmed:
        raise ValidationError("Password is required")
    return trimmed


# -------------------------------------------------------------- hostname --
def validate_hostname(name: str) -> str:
    """Validate one DNS hostname per RFC 1123; lowercase on success."""
    if not name:
        raise ValidationError("Hostname is required")
    candidate = name.strip().lower()
    if len(candidate) > 253:
        raise ValidationError(f"Hostname too long: {name!r}")
    if not _HOSTNAME_RE.match(candidate):
        raise ValidationError(f"Invalid hostname: {name!r}")
    return candidate


# ----------------------------------------------------------- hostname list --
def parse_hostname_list(csv: str) -> list[str]:
    """Split a CSV hostname string into a stripped list (no validation)."""
    if csv is None:
        return []
    return [h.strip() for h in csv.split(",") if h.strip()]


def validate_hostname_list(csv: str) -> list[str]:
    """Parse, validate, dedup-preserving-order, and cap at MAX_HOSTNAMES."""
    raw = parse_hostname_list(csv)
    if not raw:
        raise ValidationError("At least one hostname is required")
    if len(raw) > MAX_HOSTNAMES:
        raise ValidationError(
            f"Too many hostnames ({len(raw)}); maximum is {MAX_HOSTNAMES}"
        )
    seen: set[str] = set()
    result: list[str] = []
    errors: list[str] = []
    for name in raw:
        try:
            validated = validate_hostname(name)
        except ValidationError as e:
            errors.append(str(e))
            continue
        if validated in seen:
            continue
        seen.add(validated)
        result.append(validated)
    if errors:
        raise ValidationError("; ".join(errors))
    if not result:
        raise ValidationError("No valid hostnames")
    return result


# -------------------------------------------------------------- interval --
def clamp_interval(minutes: int) -> int:
    """Clamp the configured update interval to [MIN_INTERVAL_MIN, MAX_INTERVAL_MIN]."""
    try:
        v = int(minutes)
    except (TypeError, ValueError):
        v = MIN_INTERVAL_MIN
    if v < MIN_INTERVAL_MIN:
        return MIN_INTERVAL_MIN
    if v > MAX_INTERVAL_MIN:
        return MAX_INTERVAL_MIN
    return v


# ------------------------------------------------------------- user_agent --
def validate_user_agent(value: str) -> str:
    """Validate the User-Agent string (No-IP requires a meaningful UA)."""
    if not value or not value.strip():
        raise ValidationError("User-Agent is required")
    trimmed = value.strip()
    if len(trimmed) < 5:
        raise ValidationError("User-Agent is too short (min 5 characters)")
    return trimmed

