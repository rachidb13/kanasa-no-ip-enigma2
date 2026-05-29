"""Status screen — the plugin's main hub.

This is the FIRST screen the user sees when opening KANASA NO-IP. It presents
a friendly, colour-coded overview of the service: current state, WAN IP, last
result, the reason behind any failure, the per-hostname breakdown and the next
scheduled update. Settings (credentials/hostnames) are reached from here with
the GREEN button; the background service is started/stopped from the BLUE
"Service" menu. Saving settings and starting the service are deliberately
separate actions.

FR-018: WAN IP + last result + last timestamp + next update + state.
FR-019: Test Connection action.
FR-022/SC-009: all displayed strings come from ui.messages (no raw tokens).
"""
from __future__ import annotations

import time

from Components.ActionMap import ActionMap  # type: ignore[import-not-found]
from Components.config import config  # type: ignore[import-not-found]
from Components.Label import Label  # type: ignore[import-not-found]
from Screens.MessageBox import MessageBox  # type: ignore[import-not-found]
from Screens.Screen import Screen  # type: ignore[import-not-found]

from noip import config as _cfg
from noip.updater import ServiceState, UpdaterService
from noip.version import PLUGIN_NAME, version_banner

from ui import load_screen_skin
from ui import messages as _msg

__all__ = ["NoIPStatus"]


def _(s: str) -> str:
    return s


_STATE_LABELS = {
    ServiceState.STOPPED: _("Stopped"),
    ServiceState.RUNNING: _("Running"),
    ServiceState.UPDATING: _("Updating..."),
    ServiceState.BACKED_OFF: _("Error - backing off"),
    ServiceState.WAITING_FOR_NETWORK: _("Error - waiting for network"),
    ServiceState.SUSPENDED: _("Suspended - action required"),
}

_OK_GREEN = 0x00CC66
_NEUTRAL = 0xCCCCCC


def _fmt_ts(ts: int) -> str:
    if not ts:
        return _("never")
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class NoIPStatus(Screen):
    """No-IP plugin status / main screen."""

    skinName = "NoIPStatus"

    def __init__(self, session, args=None):
        # Apply the single <screen> element from NoIPPlugin.xml. Enigma2
        # needs a lone <screen>; the full <skin> wrapper renders a blank screen.
        _skin = load_screen_skin("NoIPStatus")
        if _skin:
            self.skin = _skin

        Screen.__init__(self, session)
        self.session = session
        _cfg.init()

        self["version"] = Label(version_banner())

        self["state_caption"] = Label(_("Service status"))
        self["state_value"] = Label("")

        self["wan_label"] = Label(_("WAN IP"))
        self["wan_value"] = Label("")
        self["hosts_label"] = Label(_("Hostnames"))
        self["hosts_value"] = Label("")
        self["last_label"] = Label(_("Last result"))
        self["last_value"] = Label("")
        self["ts_label"] = Label(_("Last attempt"))
        self["ts_value"] = Label("")
        self["next_label"] = Label(_("Next check"))
        self["next_value"] = Label("")

        self["reason_label"] = Label(_("Details"))
        self["reason_value"] = Label("")

        # Per-hostname breakdown (only filled for multi-hostname setups; stays
        # empty/invisible for a single hostname so there's no blank black band).
        self["hosts_detail"] = Label("")

        self["key_red"] = Label(_("Close"))
        self["key_green"] = Label(_("Settings"))
        self["key_yellow"] = Label(_("Update Now"))
        self["key_blue"] = Label(_("Service"))
        self["hint"] = Label(_("BLUE: Start / Stop / Restart / Test"))

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "MenuActions"],
            {
                "cancel": self.close,
                "red": self.close,
                "ok": self.update_now,
                "green": self.open_setup,
                "yellow": self.update_now,
                "blue": self.service_menu,
                "menu": self.service_menu,
            },
            -1,
        )

        self.setTitle("%s - %s" % (PLUGIN_NAME, _("Status")))
        self._svc = UpdaterService.instance()
        self._svc.add_listener(self._on_svc_change)
        self.onClose.append(self._unhook)
        self._action_in_flight = False
        # Colour the state value once the skin instance exists.
        self.onLayoutFinish.append(self._refresh)
        self._refresh()

    def _unhook(self):
        try:
            self._svc.remove_listener(self._on_svc_change)
        except Exception:
            pass

    def _on_svc_change(self, _svc):
        self._refresh()

    # -------------------------------------------------- rendering --
    def _set_color(self, key: str, rgb: int) -> None:
        """Best-effort dynamic foreground colour (no-op without a live skin).

        Uses skin.parseColor — the exact same path the XML uses for static
        colours that are known to render on this box — so the result is always
        opaque/visible. (Raw gRGB(int) alpha handling differs between Enigma2
        forks and was rendering text fully transparent.)
        """
        hexcolor = "#%06x" % (rgb & 0xFFFFFF)
        try:
            from skin import parseColor  # type: ignore[import-not-found]
            self[key].instance.setForegroundColor(parseColor(hexcolor))
            return
        except Exception:
            pass
        try:
            from enigma import gRGB  # type: ignore[import-not-found]
            self[key].instance.setForegroundColor(gRGB(rgb & 0xFFFFFF))
        except Exception:
            pass

    def _refresh(self):
        svc = self._svc
        state = svc.state
        rec = svc.last_record

        # Yellow key label flips when suspended.
        if state == ServiceState.SUSPENDED:
            self["key_yellow"].setText(_("Re-enable"))
        else:
            self["key_yellow"].setText(_("Update Now"))

        # Small caption shows the precise service state; the big word shows the
        # connection status (CONNECTED / DISCONNECTED / …) the user cares about.
        self["state_caption"].setText(
            _("Service: %s") % _STATE_LABELS.get(state, state.name)
        )
        word, color = self._conn_word(state, rec)
        self["state_value"].setText(word)
        self._set_color("state_value", color)

        # WAN IP + configured hostnames.
        self["wan_value"].setText(config.plugins.noip.last_known_ip.value or _("unknown"))
        hosts_cfg = config.plugins.noip.hostnames.value or ""
        self["hosts_value"].setText(hosts_cfg or _("(none configured)"))

        # Last result / attempt / next update.
        if rec is None:
            self["last_value"].setText(_("no updates yet"))
            self["ts_value"].setText(_("never"))
        else:
            self["last_value"].setText(rec.summary)
            self["ts_value"].setText(_fmt_ts(rec.timestamp))

        if state in (ServiceState.STOPPED, ServiceState.SUSPENDED):
            self["next_value"].setText(_("-"))
        elif svc.next_fire_at:
            self["next_value"].setText(_fmt_ts(svc.next_fire_at))
        else:
            self["next_value"].setText(_("-"))

        # On-screen reason — explains WHY the connection failed without the log.
        self["reason_value"].setText(self._reason_text(state, rec))
        connected = state == ServiceState.RUNNING and rec is not None and rec.overall.is_success()
        if connected:
            reason_color = _OK_GREEN
        elif rec is None or state in (ServiceState.STOPPED, ServiceState.UPDATING):
            reason_color = _NEUTRAL
        else:
            reason_color = 0xFF6655
        self._set_color("reason_value", reason_color)

        # Per-hostname breakdown (only for multi-hostname setups).
        if rec is not None and len(rec.hostnames) > 1:
            parts = []
            for host in rec.hostnames:
                outcome = rec.outcomes.get(host)
                label = "?" if outcome is None else _msg.outcome_to_short_label(outcome)
                parts.append("%s: %s" % (host, label))
            self["hosts_detail"].setText("   ".join(parts))
        else:
            self["hosts_detail"].setText("")

    def _conn_word(self, state, rec):
        """Big connection word + colour for the status card."""
        if state == ServiceState.STOPPED:
            # Service intentionally off → disconnected (muted grey).
            return _("DISCONNECTED"), 0x999999
        if state == ServiceState.SUSPENDED:
            return _("SUSPENDED"), 0xFF3B30
        if state == ServiceState.UPDATING:
            return _("CONNECTING..."), 0x33AAFF
        if state in (ServiceState.BACKED_OFF, ServiceState.WAITING_FOR_NETWORK):
            return _("DISCONNECTED"), 0xFF9900
        # RUNNING
        if rec is None:
            return _("STARTING..."), 0x33AAFF
        if rec.overall.is_success():
            return _("CONNECTED"), 0x00CC66
        return _("DISCONNECTED"), 0xFF3B30

    def _reason_text(self, state, rec) -> str:
        """Human-readable explanation of the *current* condition.

        The message tracks the live service state, not just the last record —
        so stopping the service immediately reads "stopped / not connected"
        instead of leaving a stale "Connected" line.
        """
        if state == ServiceState.STOPPED:
            return _("Disconnected - service stopped. Press BLUE to Start service.")
        if state == ServiceState.UPDATING:
            return _("Connecting...")
        if rec is None:
            return _("No update has run yet.")
        # Connected only counts while the service is actually running.
        if state == ServiceState.RUNNING and rec.overall.is_success():
            return _("Connected. %s") % rec.summary
        # Otherwise (failure / suspended / backing off / waiting) show the
        # mapped message plus the raw No-IP reply so the cause is visible.
        raw = (rec.provider_raw or "").strip()
        detail = rec.summary
        if raw:
            detail = "%s  (No-IP replied: %s)" % (detail, raw[:80])
        if state == ServiceState.SUSPENDED:
            detail = "%s  - press YELLOW to re-enable." % detail
        return detail

    # ----------------------------------------------- actions --
    def update_now(self):
        # SUSPENDED → re-enable instead of a one-off update. Checked BEFORE the
        # in-flight guard so re-enabling is always responsive (bug #4).
        if self._svc.state == ServiceState.SUSPENDED:
            self.session.openWithCallback(
                self._confirm_reenable,
                MessageBox,
                _("Re-enable automatic updates now?"),
                MessageBox.TYPE_YESNO,
            )
            return
        # STOPPED → don't silently restart the service. Ask first, so pressing
        # Update Now never "auto-connects" a service the user deliberately
        # stopped.
        if self._svc.state == ServiceState.STOPPED:
            self.session.openWithCallback(
                self._confirm_start,
                MessageBox,
                _("The service is stopped. Start service and connect now?"),
                MessageBox.TYPE_YESNO,
            )
            return
        if self._action_in_flight:
            return
        self._action_in_flight = True
        self["reason_value"].setText(_("Updating..."))
        d = self._svc.request_update_now()

        def _done(record):
            self._action_in_flight = False
            self._refresh()
            return record

        d.addBoth(_done)

    def _confirm_reenable(self, confirmed):
        if confirmed:
            # self._svc is the process-wide singleton, so start() takes effect
            # immediately — no screen reload required.
            self._svc.start()
            self._refresh()

    def _confirm_start(self, confirmed):
        if confirmed:
            self._svc.start()
            self._refresh()

    # ----------------------------------------- service controls --
    def service_menu(self):
        """BLUE / MENU → Start / Stop / Restart / Test the service (#6)."""
        from Screens.ChoiceBox import ChoiceBox

        choices = [
            (_("Start service"), "start"),
            (_("Stop service"), "stop"),
            (_("Restart service"), "restart"),
            (_("Test connection (no state change)"), "test"),
        ]
        self.session.openWithCallback(
            self._service_menu_cb,
            ChoiceBox,
            title=_("Service control - currently: %s")
            % _STATE_LABELS.get(self._svc.state, self._svc.state.name),
            list=choices,
        )

    def _service_menu_cb(self, choice):
        if not choice:
            return
        action = choice[1]
        if action == "start":
            self._svc.start()
        elif action == "stop":
            self._svc.shutdown()
        elif action == "restart":
            self._svc.restart()
        elif action == "test":
            self.test_connection()
            return
        self._refresh()

    def test_connection(self):
        if self._action_in_flight:
            return
        self._action_in_flight = True
        self["reason_value"].setText(_("Testing connection..."))
        d = self._svc.test_connection()

        def _done(record):
            self._action_in_flight = False
            self._refresh()
            try:
                self.session.open(
                    MessageBox,
                    _("Test result: %s") % record.summary,
                    type=MessageBox.TYPE_INFO,
                    timeout=8,
                )
            except Exception:
                pass
            return record

        d.addBoth(_done)

    def open_setup(self):
        from ui.setup_screen import NoIPSetup
        self.session.open(NoIPSetup)
