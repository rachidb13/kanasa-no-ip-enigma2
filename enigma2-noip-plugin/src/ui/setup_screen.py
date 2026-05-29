"""T026 — Setup screen (ConfigListScreen) for the No-IP plugin.

Constitution §VI: inherits from ConfigListScreen+Screen; skin from
NoIPPlugin.xml; key bindings via Enigma2 ActionMap; never touches config
namespaces outside config.plugins.noip.*.

FR-002, FR-003, FR-005: full Setup with masked password + validation on save.
"""
from __future__ import annotations

from Components.ActionMap import ActionMap  # type: ignore[import-not-found]
from Components.config import (  # type: ignore[import-not-found]
    config,
    getConfigListEntry,
)
from Components.ConfigList import ConfigListScreen  # type: ignore[import-not-found]
from Components.Label import Label  # type: ignore[import-not-found]
from Screens.MessageBox import MessageBox  # type: ignore[import-not-found]
from Screens.Screen import Screen  # type: ignore[import-not-found]

from noip import config as _cfg
from noip import validators as _vld
from noip.updater import UpdaterService
from noip.version import PLUGIN_NAME, version_banner

from ui import load_screen_skin

__all__ = ["NoIPSetup"]


def _(s: str) -> str:  # gettext placeholder
    return s


class NoIPSetup(ConfigListScreen, Screen):
    """No-IP plugin setup screen."""

    skinName = "NoIPSetup"

    def __init__(self, session, args=None):
        # Apply the single <screen> element from NoIPPlugin.xml. Enigma2
        # needs a lone <screen>; the full <skin> wrapper renders a blank screen.
        _skin = load_screen_skin("NoIPSetup")
        if _skin:
            self.skin = _skin

        Screen.__init__(self, session)
        self.session = session
        _cfg.init()
        noip = config.plugins.noip

        entries = [
            getConfigListEntry(_("Provider"),          noip.provider),
            getConfigListEntry(_("Username / Email"),   noip.username),
            getConfigListEntry(_("Password"),           noip.password),
            getConfigListEntry(_("Hostnames (comma-separated)"), noip.hostnames),
            getConfigListEntry(_("Check WAN IP every (minutes)"), noip.interval_minutes),
            getConfigListEntry(_("Start on boot"),     noip.autostart),
            getConfigListEntry(_("Debug mode"),         noip.debug),
            getConfigListEntry(_("User-Agent"),         noip.user_agent),
        ]
        ConfigListScreen.__init__(self, entries)

        self["key_red"] = Label(_("Cancel"))
        self["key_green"] = Label(_("Save"))
        self["version"] = Label(version_banner())

        self["actions"] = ActionMap(
            ["SetupActions", "ColorActions"],
            {
                "cancel": self.keyCancel,
                "red": self.keyCancel,
                "green": self.keySave,
                "save": self.keySave,
            },
            -2,
        )
        self.setTitle("%s - %s" % (PLUGIN_NAME, _("Settings")))

    # -- save with validation ---------------------------------------
    def keySave(self):  # noqa: N802 — Enigma2 naming
        noip = config.plugins.noip
        try:
            _vld.validate_username(noip.username.value)
            _vld.validate_password(noip.password.value)
            _vld.validate_hostname_list(noip.hostnames.value)
            _vld.clamp_interval(int(noip.interval_minutes.value))
            _vld.validate_user_agent(noip.user_agent.value)
        except _vld.ValidationError as exc:
            self.session.open(
                MessageBox,
                _("Configuration is invalid:\n%s") % str(exc),
                type=MessageBox.TYPE_ERROR,
                timeout=10,
            )
            return

        # Persist every ConfigElement in the list, then flush to disk
        # (config.plugins.noip.save() + configfile.save() via _cfg.save()).
        # We do NOT call ConfigListScreen.keySave() here because it closes the
        # screen before we can apply the config to logging.
        for entry in self["config"].list:
            try:
                entry[1].save()
            except Exception:
                pass
        _cfg.save()

        # Apply to logging, then reload the running updater's config WITHOUT
        # changing its run state. Saving settings and starting the service are
        # deliberately separate actions: the user starts/stops the service from
        # the Status screen.
        try:
            from noip import logger as _log
            _log.set_redaction_password(noip.password.value)
            _log.set_debug(bool(noip.debug.value))
            _log.get_logger().info("SETUP saved — reloading config (run state unchanged)")
        except Exception:
            pass
        try:
            UpdaterService.instance().reload_config()
        except Exception:
            pass

        # Return to the Status screen this Setup was opened from.
        self.close()

