"""T018 — Enigma2 ConfigElement schema for the No-IP plugin.

See contracts/config-schema.md for the canonical key tree.

Constitution §VI: all keys live exclusively under config.plugins.noip.*.
Constitution §I/II: Enigma2 imports are guarded so this module is importable
on desktop Python 3.12 with the test stubs (see tests/conftest.py).
"""
from __future__ import annotations

from typing import Any, Callable

from Components.config import (  # type: ignore[import-not-found]
    ConfigPassword,
    ConfigSelection,
    ConfigSubsection,
    ConfigText,
    ConfigYesNo,
    config,
)

from providers import registry

__all__ = [
    "init",
    "save",
    "attach_save_notifier",
    "DEFAULT_USER_AGENT",
]

DEFAULT_USER_AGENT = "Enigma2-NoIP-Plugin/1.0 (contact@example.com)"

_INITIALISED = False
_SAVE_NOTIFIERS: list[Callable[[], None]] = []


def init() -> None:
    """Initialise the config tree (idempotent)."""
    global _INITIALISED
    if _INITIALISED:
        return

    if not hasattr(config, "plugins"):
        config.plugins = ConfigSubsection()  # type: ignore[attr-defined]
    config.plugins.noip = ConfigSubsection()  # type: ignore[attr-defined]
    noip = config.plugins.noip

    provider_choices = registry.all_display() or [("noip", "No-IP")]
    noip.provider = ConfigSelection(
        choices=[pid for pid, _ in provider_choices], default="noip"
    )
    noip.username = ConfigText(default="", fixed_size=False)
    noip.password = ConfigPassword(default="", fixed_size=False)
    noip.hostnames = ConfigText(default="", fixed_size=False)
    # 1- and 5-minute options removed: No-IP asks clients not to poll/update
    # that frequently. Change-detection (see updater) means a longer interval
    # has no downside — we only contact No-IP when the WAN IP actually changes.
    noip.interval_minutes = ConfigSelection(
        choices=["15", "30", "60", "360", "720", "1440"], default="30"
    )
    noip.autostart = ConfigYesNo(default=False)
    noip.debug = ConfigYesNo(default=False)
    noip.user_agent = ConfigText(default=DEFAULT_USER_AGENT, fixed_size=False)
    noip.last_known_ip = ConfigText(default="", fixed_size=False)
    # Epoch seconds of the last update actually sent to No-IP (success). Used
    # for the periodic keep-alive force-update so the hostname never expires.
    noip.last_update_ts = ConfigText(default="0", fixed_size=False)
    _INITIALISED = True
    try:
        from noip import logger as _log
        _log.get_logger().info(
            "CONFIG init: provider=%s user=%r hosts=%r interval=%s autostart=%s debug=%s",
            noip.provider.value, noip.username.value, noip.hostnames.value,
            noip.interval_minutes.value, noip.autostart.value, noip.debug.value,
        )
    except Exception:  # pragma: no cover — logging must never break init
        pass


def save() -> None:
    """Persist all config.plugins.noip.* entries and notify observers."""
    init()
    try:
        config.plugins.noip.save()  # type: ignore[attr-defined]
        try:
            from Components.config import configfile  # type: ignore[import-not-found]
            configfile.save()  # persist to /etc/enigma2/settings on disk
        except Exception:  # pragma: no cover — desktop stub
            pass
    except Exception:  # pragma: no cover — desktop stub
        pass
    try:
        from noip import logger as _log
        _log.get_logger().info("CONFIG save: persisted config.plugins.noip.*")
    except Exception:  # pragma: no cover
        pass
    for cb in list(_SAVE_NOTIFIERS):
        try:
            cb()
        except Exception:  # pragma: no cover — defensive
            pass


def attach_save_notifier(callback: Callable[[], None]) -> None:
    """Register a callback invoked after every successful save()."""
    init()
    if callback not in _SAVE_NOTIFIERS:
        _SAVE_NOTIFIERS.append(callback)


def get(key: str, default: Any = None) -> Any:
    """Convenience reader for noip.<key>.value."""
    init()
    try:
        return getattr(config.plugins.noip, key).value  # type: ignore[attr-defined]
    except AttributeError:
        return default

