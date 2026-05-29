"""T028 + T035 — Enigma2 plugin entry point.

Two PluginDescriptors are registered:
  - WHERE_PLUGINMENU: opens the Setup screen from the plugin menu (FR-001)
  - WHERE_AUTOSTART + WHERE_SESSIONSTART: starts the UpdaterService
    singleton on boot / GUI session start (FR-015, Constitution §V)

Importing this module triggers provider registration via the providers
package import (which in turn imports providers.noip).
"""
from __future__ import annotations

import os as _os
import sys as _sys

# Ensure the plugin's own directory is on sys.path so that sub-packages
# (noip, providers, ui) can be imported as top-level absolute packages.
# Enigma2 plugin loaders do not always add the plugin dir automatically.
_PLUGIN_DIR = _os.path.dirname(_os.path.abspath(__file__))
if _PLUGIN_DIR not in _sys.path:
    _sys.path.insert(0, _PLUGIN_DIR)

from Plugins.Plugin import PluginDescriptor  # type: ignore[import-not-found]

# Side effect: registers NoIPProvider in providers.registry.
import providers  # noqa: F401

from noip import config as _cfg
from noip import logger as _log
from noip.updater import UpdaterService
from noip.version import PLUGIN_DESCRIPTION, PLUGIN_NAME

__all__ = ["Plugins"]

# Strong reference to the running service so it survives past _autostart()
# returning. (UpdaterService.instance() also keeps a module-level strong ref,
# but holding one here too makes the boot intent explicit.)
_SERVICE = None


# ----------------------------------------------------- menu entry --
def _open_main(session, **kwargs):  # noqa: ARG001
    # The plugin now opens on the Status (main) screen. Settings are reached
    # from there via the GREEN button, so the user lands on a friendly status
    # overview instead of a raw config list.
    from ui.main_screen import NoIPStatus
    _cfg.init()
    session.open(NoIPStatus)


# --------------------------------------------- autostart entry --
def _autostart(reason, **kwargs):  # noqa: ARG001
    """
    reason == 0 → start; reason == 1 → shutdown.
    Constitution §V: self-heal stale timers; never duplicate.
    """
    global _SERVICE
    _cfg.init()
    log = _log.get_logger()
    log.info("AUTOSTART hook: reason=%s", reason)

    if reason == 1:
        try:
            UpdaterService.instance().shutdown()
        except Exception as exc:  # pragma: no cover — defensive
            log.warning("autostart shutdown error: %s", exc)
        return

    # reason 0: start (or restart)
    try:
        from Components.config import config  # type: ignore[import-not-found]
        autostart_on = bool(config.plugins.noip.autostart.value)
        _log.set_redaction_password(config.plugins.noip.password.value)
        _log.set_debug(bool(config.plugins.noip.debug.value))
        log.info("AUTOSTART: config loaded, autostart=%s debug=%s",
                 autostart_on, bool(config.plugins.noip.debug.value))
    except Exception as exc:
        log.warning("AUTOSTART: config load failed (%s); defaulting autostart off", exc)
        autostart_on = False

    svc = UpdaterService.instance()
    _SERVICE = svc  # keep alive for the whole process lifetime
    # Always shutdown first to cancel any stale timer (Constitution §V).
    try:
        svc.shutdown()
    except Exception:
        pass
    if autostart_on:
        svc.start()
        log.info("AUTOSTART: UpdaterService started — scheduler initialising")
    else:
        log.info("AUTOSTART: 'Start on boot' disabled — service remains stopped")


# ------------------------------------------------------- Plugins --
def Plugins(**kwargs):  # noqa: N802 — Enigma2 ABI
    return [
        PluginDescriptor(
            name=PLUGIN_NAME,
            description=PLUGIN_DESCRIPTION,
            where=PluginDescriptor.WHERE_PLUGINMENU,
            icon="icon.png",
            fnc=_open_main,
        ),
        PluginDescriptor(
            where=[
                PluginDescriptor.WHERE_AUTOSTART,
                PluginDescriptor.WHERE_SESSIONSTART,
            ],
            fnc=_autostart,
        ),
    ]

