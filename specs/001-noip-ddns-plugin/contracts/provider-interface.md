# Contract: Provider Interface

**Scope**: Internal Python contract every concrete DDNS provider MUST implement.
This is the seam that satisfies FR-023 (extensibility).

**Location**: `enigma2-noip-plugin/src/providers/base.py`

---

## Module: `providers.base`

```python
# providers/base.py
from __future__ import annotations
from dataclasses import dataclass
from typing import Sequence

__all__ = ["ProviderResult", "Provider"]


@dataclass(frozen=True)
class ProviderResult:
    """Result of parsing a provider's HTTP response.

    Producers MUST NOT include the user's password in any field.
    """
    per_hostname: dict[str, "UpdateOutcome"]   # outcome per hostname targeted
    detected_ip: str | None                    # WAN IP echoed by provider, if any
    retry_after_seconds: int | None            # provider-directed cool-down, if any
    raw_truncated: str                         # response body truncated to 512 bytes


class Provider:
    """Abstract DDNS provider contract.

    Concrete providers MUST:
      - Set `id` and `display_name` as class attributes.
      - Be importable without network access (pure function bodies).
      - NEVER log or echo the password.
      - Build only the URL/headers — they MUST NOT perform I/O themselves.
    """

    id: str = ""                # e.g., "noip"
    display_name: str = ""      # e.g., "No-IP"
    default_user_agent: str = ""

    def build_request(
        self,
        username: str,
        password: str,
        hostnames: Sequence[str],
        user_agent: str,
    ) -> tuple[str, dict[str, str]]:
        """Return (url, headers) for the HTTP GET that performs the update.

        - `url` MUST be an absolute https:// URL.
        - `headers` MUST include `User-Agent` and `Authorization` keys.
        - Implementations MUST URL-quote hostnames.
        """
        raise NotImplementedError

    def parse_response(
        self,
        http_status: int,
        body_text: str,
        targeted_hostnames: Sequence[str],
    ) -> ProviderResult:
        """Translate the provider's raw HTTP response into a ProviderResult.

        - MUST be deterministic and side-effect free.
        - MUST cover all known provider tokens; unknown tokens map to
          UpdateOutcome.ERR_UNKNOWN.
        - MUST NOT raise on malformed input; instead return ERR_UNKNOWN for
          all targeted hostnames.
        """
        raise NotImplementedError
```

---

## Module: `providers.registry`

```python
# providers/registry.py
from __future__ import annotations
from typing import Iterable
from .base import Provider

__all__ = ["register", "get", "all_ids", "all_display"]

_REGISTRY: dict[str, type[Provider]] = {}


def register(cls: type[Provider]) -> type[Provider]:
    """Decorator for concrete provider classes. Idempotent on re-import."""
    if not cls.id:
        raise ValueError("Provider missing id")
    _REGISTRY[cls.id] = cls
    return cls


def get(provider_id: str) -> Provider:
    """Return a singleton instance of the requested provider."""
    cls = _REGISTRY[provider_id]
    return cls()


def all_ids() -> list[str]:
    return sorted(_REGISTRY.keys())


def all_display() -> list[tuple[str, str]]:
    """Return [(id, display_name), ...] for use in ConfigSelection."""
    return sorted((cls.id, cls.display_name) for cls in _REGISTRY.values())
```

---

## Conformance tests (every provider MUST pass)

These tests live in `tests/test_provider_contract.py` and run against every
class registered with `providers.registry`.

1. **C-001**: `cls.id` is non-empty, lowercase, ASCII, no whitespace.
2. **C-002**: `cls.display_name` is non-empty.
3. **C-003**: `build_request("u", "p", ["a.example.com"], "UA/1.0")` returns
   `(url, headers)` where `url.startswith("https://")` and headers contain
   keys `"User-Agent"` and `"Authorization"`.
4. **C-004**: `parse_response(200, "good 1.2.3.4", ["a.example.com"])`
   returns a `ProviderResult` with `per_hostname["a.example.com"]` equal to
   `UpdateOutcome.OK_UPDATED` and `detected_ip == "1.2.3.4"`.
5. **C-005**: `parse_response(200, "<some garbage>", ["a.example.com"])`
   returns `UpdateOutcome.ERR_UNKNOWN` and does NOT raise.
6. **C-006**: The password argument value never appears in the returned
   `ProviderResult.raw_truncated` (defence-in-depth on FR-021).
7. **C-007**: `build_request` is a pure function — calling it twice with the
   same arguments returns equal `(url, headers)`.

---

## Adding a new provider (DuckDNS / Dynu / Cloudflare DDNS)

A future provider author:

1. Creates `providers/duckdns.py` (for example).
2. Subclasses `Provider`, sets `id = "duckdns"`, `display_name = "DuckDNS"`.
3. Implements `build_request` and `parse_response` per their API docs.
4. Decorates the class with `@register` from `providers.registry`.
5. Imports the new module from `providers/__init__.py` so it self-registers
   at plugin load.
6. Adds the new id to the `ConfigSelection` choices in `noip/config.py`.

**No changes** to `ui/`, `updater.py`, `logger.py`, or the packaging are
required. This is the test for FR-023 / Constitution §VII.

