"""T017 — provider registry."""
from __future__ import annotations

from providers.base import Provider

__all__ = ["register", "get", "all_ids", "all_display"]

_REGISTRY: dict[str, type[Provider]] = {}


def register(cls: type[Provider]) -> type[Provider]:
    """Decorator for concrete provider classes. Idempotent on re-import."""
    if not cls.id:
        raise ValueError("Provider missing 'id' class attribute")
    _REGISTRY[cls.id] = cls
    return cls


def get(provider_id: str) -> Provider:
    """Return a fresh instance of the requested provider."""
    if provider_id not in _REGISTRY:
        raise KeyError(f"Unknown provider: {provider_id!r}")
    return _REGISTRY[provider_id]()


def all_ids() -> list[str]:
    return sorted(_REGISTRY.keys())


def all_display() -> list[tuple[str, str]]:
    """Return [(id, display_name), ...] for use in ConfigSelection."""
    return sorted((cls.id, cls.display_name) for cls in _REGISTRY.values())

