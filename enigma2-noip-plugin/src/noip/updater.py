"""T023 + T034 + T042 + T046 — UpdaterService singleton.

Combines:
- T023 (US1): single-flight Update Now, RingBuffer history, last_known_ip cache
- T034 (US2): full state machine + eTimer scheduling + connectivity probe
- T042 (US3): per-hostname result tracking
- T046 (US4): test_connection() that doesn't mutate state

Constitution §III (bounded buffer), §IV (non-blocking via Twisted),
§V (singleton + self-heal timer state), §VII (one-way deps: no UI imports).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional

from providers import registry
from providers.base import ProviderResult, UpdateOutcome

from noip import config as _config
from noip import logger as _log
from noip import network as _net
from noip import validators as _vld
from noip.ring_buffer import RingBuffer

__all__ = ["UpdaterService", "ServiceState", "UpdateRecord", "HISTORY_MAXLEN"]

HISTORY_MAXLEN = 50
# How many *consecutive* account-fatal (auth / bad-agent) failures before the
# service suspends itself and asks for user action. >1 absorbs intermittent
# No-IP rejections that succeed on the next attempt.
AUTH_FAIL_THRESHOLD = 3
# Keep-alive: even if the WAN IP hasn't changed, send one update at least this
# often so No-IP doesn't expire the hostname for inactivity. The No-IP DUC uses
# a similar periodic refresh; 25 days stays comfortably under No-IP's window.
FORCE_UPDATE_INTERVAL_S = 25 * 24 * 3600


class ServiceState(Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    UPDATING = "updating"
    BACKED_OFF = "backed_off"
    WAITING_FOR_NETWORK = "waiting_for_network"
    SUSPENDED = "suspended"


@dataclass
class UpdateRecord:
    timestamp: int
    hostnames: list[str]
    detected_ip: Optional[str]
    outcomes: dict[str, UpdateOutcome]
    summary: str
    provider_raw: str = ""
    # False when the record represents a *skipped* scheduled update (WAN IP
    # unchanged → No-IP was not contacted). Distinguishes a real keep-alive
    # send from a no-op skip.
    contacted_provider: bool = True

    @property
    def overall(self) -> UpdateOutcome:
        if not self.outcomes:
            return UpdateOutcome.ERR_UNKNOWN
        result = ProviderResult(per_hostname=self.outcomes)
        return result.overall()


# Strong module-level reference. A weak reference here let the only running
# UpdaterService be garbage-collected as soon as the screen / autostart hook
# that created it returned — killing the scheduler timer and resetting state
# (root cause of bugs #1/#2/#3/#9). Keep a strong ref so the singleton lives
# for the whole Enigma2 process.
_INSTANCE: "UpdaterService | None" = None


class UpdaterService:
    """Singleton service managing update lifecycle.

    Use UpdaterService.instance() to obtain the shared instance.
    """

    # ------------------------------------------------- singleton --
    @classmethod
    def instance(cls) -> "UpdaterService":
        global _INSTANCE
        if _INSTANCE is None:
            _INSTANCE = cls()
        return _INSTANCE

    # ------------------------------------------------- lifecycle --
    def __init__(self) -> None:
        self._state: ServiceState = ServiceState.STOPPED
        self._timer = None  # eTimer, created lazily
        self._timer_conn = None  # signal connection handle
        self._in_flight = None  # Deferred[UpdateRecord] | None
        self._history: RingBuffer[UpdateRecord] = RingBuffer(maxlen=HISTORY_MAXLEN)
        self._back_off_until: int = 0
        self._attempt: int = 0
        self._notifiers: list[Callable[["UpdaterService"], None]] = []
        self._last_record: UpdateRecord | None = None
        self._next_fire_at: int = 0
        self._probe_handle = None
        # Consecutive account-fatal (auth / bad-agent) failures. We tolerate
        # one transient blip and only SUSPEND after AUTH_FAIL_THRESHOLD in a
        # row, so a single fluke from No-IP doesn't force a manual re-enable.
        self._auth_fail_streak: int = 0

    # ------------------------------------------------- public API --
    def start(self) -> None:
        """Start the scheduler (self-heals stale timers per Constitution §V)."""
        log = _log.get_logger()
        self._cancel_timer()  # cancel any pre-existing timer (R-009)
        self._cancel_probe()
        self._attempt = 0
        self._auth_fail_streak = 0
        if self._state == ServiceState.SUSPENDED:
            log.info("SERVICE start: resuming from SUSPENDED on user action")
        self._transition(ServiceState.RUNNING)
        self._schedule_next(0)  # fire ASAP after start
        log.info("SERVICE start: scheduler running, first update fires immediately")
        self._notify()

    def shutdown(self) -> None:
        """Stop all activity; safe to call multiple times."""
        self._cancel_timer()
        self._cancel_probe()
        self._transition(ServiceState.STOPPED)
        _log.get_logger().info("SERVICE stop: scheduler cancelled, state STOPPED")
        self._notify()

    def restart(self) -> None:
        """Stop then start the scheduler (user-facing 'Restart Service')."""
        _log.get_logger().info("SERVICE restart requested")
        self.shutdown()
        self.start()

    def notify_config_changed(self) -> None:
        """Re-arm timer with new interval; handle autostart toggle."""
        log = _log.get_logger()
        autostart = _config.get("autostart", False)
        log.info(
            "CONFIG changed: autostart=%s state=%s interval=%smin",
            autostart, self._state.name, _config.get("interval_minutes", "?"),
        )
        if not autostart:
            if self._state != ServiceState.STOPPED:
                log.info("CONFIG: autostart off — stopping service")
                self.shutdown()
            else:
                self._notify()
            return
        # autostart on — (re)start so the saved config takes effect immediately
        # and the Status screen reflects connectivity right after the first save.
        if self._state in (ServiceState.STOPPED, ServiceState.SUSPENDED):
            log.info("CONFIG: autostart on — starting service")
            self.start()
        else:
            interval_s = self._configured_interval_s()
            log.info("CONFIG: autostart on — re-arming timer (%ss) and refreshing", interval_s)
            self._schedule_next(interval_s)
            self._notify()

    def reload_config(self) -> None:
        """Re-read config WITHOUT changing run state (save ≠ start).

        Used by the Setup screen on Save: the user explicitly controls
        Start/Stop from the Status screen, so saving must never start or stop
        the service. If the service is already RUNNING we just re-arm the timer
        so a new interval takes effect.
        """
        log = _log.get_logger()
        if self._state == ServiceState.RUNNING:
            interval_s = self._configured_interval_s()
            log.info("CONFIG reloaded: service running — re-arming timer (%ss)", interval_s)
            self._schedule_next(interval_s)
        else:
            log.info("CONFIG reloaded: service %s — no run-state change", self._state.name)
        self._notify()

    def request_update_now(self):
        """User-initiated update. Returns Deferred[UpdateRecord]."""
        if self._in_flight is not None:
            _log.get_logger().info("Update already in flight; returning existing Deferred")
            return self._in_flight
        return self._run_update(commit=True, source="manual")

    def test_connection(self):
        """T046 — one-shot update that does NOT mutate state.

        Returns Deferred[UpdateOutcome] (or ERR_NETWORK on transport failure).
        """
        return self._run_update(commit=False, source="test")

    @property
    def state(self) -> ServiceState:
        return self._state

    @property
    def history(self) -> RingBuffer[UpdateRecord]:
        return self._history

    @property
    def last_record(self) -> UpdateRecord | None:
        return self._last_record

    @property
    def next_fire_at(self) -> int:
        return self._next_fire_at

    def add_listener(self, cb: Callable[["UpdaterService"], None]) -> None:
        if cb not in self._notifiers:
            self._notifiers.append(cb)

    def remove_listener(self, cb: Callable[["UpdaterService"], None]) -> None:
        if cb in self._notifiers:
            self._notifiers.remove(cb)

    # ------------------------------------------------- internals --
    def _configured_interval_s(self) -> int:
        try:
            mins = int(_config.get("interval_minutes", "30"))
        except (TypeError, ValueError):
            mins = 30
        return _vld.clamp_interval(mins) * 60

    def _read_credentials(self) -> tuple[str, str, list[str], str, str]:
        provider_id = _config.get("provider", "noip") or "noip"
        username = _config.get("username", "")
        password = _config.get("password", "")
        hostnames_csv = _config.get("hostnames", "")
        user_agent = _config.get("user_agent", _config.DEFAULT_USER_AGENT)
        try:
            hostnames = _vld.validate_hostname_list(hostnames_csv)
        except _vld.ValidationError:
            hostnames = []
        return provider_id, username, password, hostnames, user_agent  # type: ignore[return-value]

    def _force_update_due(self) -> bool:
        """True if a keep-alive update should be sent even if the IP is the
        same (No-IP would otherwise expire the hostname for inactivity)."""
        try:
            last = int(_config.get("last_update_ts", "0") or "0")
        except (TypeError, ValueError):
            last = 0
        if last <= 0:
            return True  # never sent a real update yet
        return (time.time() - last) >= FORCE_UPDATE_INTERVAL_S

    def _run_update(self, commit: bool, source: str = "scheduled"):
        from twisted.internet import defer  # type: ignore[import-not-found]
        from noip import messages as _msg  # domain-layer mapping (Constitution §VII)

        log = _log.get_logger()
        d_out: "defer.Deferred[UpdateRecord]" = defer.Deferred()

        provider_id, username, password, hostnames, user_agent = self._read_credentials()
        log.info(
            "UPDATE start [%s]: provider=%s user=%r hosts=%s passlen=%d commit=%s",
            source, provider_id, username, ",".join(hostnames) or "(none)",
            len(password or ""), commit,
        )

        def _finish(record: UpdateRecord) -> None:
            if commit:
                self._record_outcome(record)
            d_out.callback(record)

        def _simple_record(outcome: UpdateOutcome, detected_ip=None,
                           contacted=True) -> UpdateRecord:
            return UpdateRecord(
                timestamp=int(time.time()),
                hostnames=hostnames,
                detected_ip=detected_ip,
                outcomes={h: outcome for h in hostnames},
                summary=_msg.outcome_to_message(outcome),
                contacted_provider=contacted,
            )

        if not hostnames or not username or not password:
            log.warning("Update skipped [%s]: incomplete configuration", source)
            _finish(_simple_record(UpdateOutcome.ERR_UNKNOWN))
            return self._arm_in_flight(d_out, commit)

        try:
            provider = registry.get(provider_id)
        except KeyError:
            log.error("Unknown provider %r", provider_id)
            _finish(_simple_record(UpdateOutcome.ERR_UNKNOWN))
            return self._arm_in_flight(d_out, commit)

        # ---- the actual provider call (shared by forced + changed paths) ----
        def _send_to_provider():
            if commit:
                self._transition(ServiceState.UPDATING)
            req_d = _net.perform_update(provider, username, password, hostnames, user_agent)

            def _on_result(result: ProviderResult):
                overall = result.overall()
                record = UpdateRecord(
                    timestamp=int(time.time()),
                    hostnames=hostnames,
                    detected_ip=result.detected_ip,
                    outcomes=result.per_hostname,
                    summary=_msg.outcome_to_message(overall),
                    provider_raw=result.raw_truncated,
                    contacted_provider=True,
                )
                log.info(
                    "UPDATE result [%s]: outcome=%s ip=%s per_host=%s",
                    source, overall.name, record.detected_ip or "?",
                    {h: o.name for h, o in result.per_hostname.items()},
                )
                # Raw No-IP response is logged for every contacted update so a
                # scheduled-only auth failure can be diagnosed.
                log.info("UPDATE raw [%s]: %r", source, record.provider_raw or "(empty)")
                _finish(record)
                return result

            req_d.addCallback(_on_result)

        # Manual "Update Now" and Test always force a send (the user asked for
        # it). Scheduled ticks behave like the No-IP DUC: detect the WAN IP and
        # only contact No-IP if it changed (or a keep-alive is due).
        force = source in ("manual", "test")
        if force:
            log.info("UPDATE [%s]: forced send", source)
            _send_to_provider()
            return self._arm_in_flight(d_out, commit)

        last_ip = _config.get("last_known_ip", "") or ""
        force_due = self._force_update_due()
        ip_d = _net.detect_public_ip(user_agent)

        def _on_ip(current_ip):
            if not current_ip:
                # Couldn't detect the WAN IP, but No-IP itself may be perfectly
                # reachable. Fall back to contacting No-IP directly (it reports
                # the IP and the real connectivity) rather than crying "no
                # internet" — perform_update returns ERR_NETWORK only if No-IP
                # is genuinely unreachable.
                log.info(
                    "UPDATE [scheduled]: WAN IP detection failed — "
                    "contacting No-IP directly as fallback",
                )
                _send_to_provider()
                return current_ip
            if current_ip == last_ip and not force_due:
                log.info(
                    "UPDATE [scheduled]: WAN IP unchanged (%s) — not contacting No-IP",
                    current_ip,
                )
                rec = UpdateRecord(
                    timestamp=int(time.time()),
                    hostnames=hostnames,
                    detected_ip=current_ip,
                    outcomes={h: UpdateOutcome.OK_NOCHANGE for h in hostnames},
                    summary=_msg.outcome_to_message(UpdateOutcome.OK_NOCHANGE),
                    contacted_provider=False,
                )
                _finish(rec)
                return current_ip
            why = "keep-alive due" if (current_ip == last_ip) else "WAN IP changed %s→%s" % (
                last_ip or "?", current_ip)
            log.info("UPDATE [scheduled]: %s — contacting No-IP", why)
            _send_to_provider()
            return current_ip

        ip_d.addCallback(_on_ip)
        return self._arm_in_flight(d_out, commit)

    def _arm_in_flight(self, d_out, commit: bool):
        """Register the in-flight Deferred (single-flight) and return it."""
        if commit:
            self._in_flight = d_out

            def _clear_in_flight(_record):
                self._in_flight = None
                return _record

            d_out.addBoth(_clear_in_flight)
        return d_out

    def _record_outcome(self, record: UpdateRecord) -> None:
        self._history.push(record)
        self._last_record = record

        if record.detected_ip and record.overall.is_success():
            try:
                from Components.config import config  # type: ignore[import-not-found]
                config.plugins.noip.last_known_ip.value = record.detected_ip
                config.plugins.noip.last_known_ip.save()  # type: ignore[attr-defined]
                # Only stamp the keep-alive timer when we actually sent an
                # update to No-IP (not on a skipped "IP unchanged" tick).
                if record.contacted_provider:
                    config.plugins.noip.last_update_ts.value = str(record.timestamp)
                    config.plugins.noip.last_update_ts.save()  # type: ignore[attr-defined]
            except Exception:  # pragma: no cover
                pass

        # Update attempt counter and schedule next fire.
        overall = record.overall
        if overall.is_success():
            self._attempt = 0
            self._auth_fail_streak = 0
        else:
            self._attempt += 1

        log = _log.get_logger()
        # State transition based on outcome.
        if overall == UpdateOutcome.ERR_ABUSE:
            # Abuse is a deliberate No-IP block — suspend immediately.
            log.warning("OUTCOME abuse → SUSPENDED (raw=%r)", record.provider_raw)
            self._auth_fail_streak = 0
            self._transition(ServiceState.SUSPENDED)
            self._cancel_timer()
        elif overall.is_fatal_for_account():
            # ERR_AUTH / ERR_BAD_AGENT. Tolerate intermittent rejections: only
            # SUSPEND after AUTH_FAIL_THRESHOLD consecutive failures, otherwise
            # back off briefly and retry (the creds usually work next time).
            self._auth_fail_streak += 1
            if self._auth_fail_streak >= AUTH_FAIL_THRESHOLD:
                log.warning(
                    "OUTCOME %s ×%d → SUSPENDED (user action required); raw=%r",
                    overall.name, self._auth_fail_streak, record.provider_raw,
                )
                self._transition(ServiceState.SUSPENDED)
                self._cancel_timer()
            else:
                # Quick auto-retry so an intermittent rejection recovers on its
                # own (15s, 30s, …) instead of needing repeated manual clicks.
                retry_s = min(15 * self._auth_fail_streak, 60)
                log.warning(
                    "OUTCOME %s (%d/%d) — retrying in %ss before suspending; raw=%r",
                    overall.name, self._auth_fail_streak, AUTH_FAIL_THRESHOLD,
                    retry_s, record.provider_raw,
                )
                self._transition(ServiceState.BACKED_OFF)
                self._schedule_next(retry_s)
        elif overall == UpdateOutcome.ERR_NETWORK:
            self._transition(ServiceState.WAITING_FOR_NETWORK)
            self._start_probe_cycle()
        elif overall == UpdateOutcome.ERR_PROVIDER:
            self._transition(ServiceState.BACKED_OFF)
            interval = self._configured_interval_s()
            delay = _net.compute_next_delay(overall, self._attempt, interval) or interval
            self._schedule_next(delay)
        else:
            self._transition(ServiceState.RUNNING)
            interval = self._configured_interval_s()
            delay = _net.compute_next_delay(overall, self._attempt, interval) or interval
            self._schedule_next(delay)

        self._notify()

    def _ensure_timer(self):
        """Create the eTimer once and connect _on_timer exactly once.

        The previous code appended _on_timer to the timeout signal on every
        _schedule_next call, so after a few cycles the callback fired N times
        per tick. Connecting once avoids duplicate firings.
        """
        if self._timer is not None:
            return self._timer
        try:
            from enigma import eTimer  # type: ignore[import-not-found]
        except Exception:  # pragma: no cover — desktop stub may not have eTimer
            return None
        self._timer = eTimer()
        try:
            self._timer_conn = self._timer.timeout.get().append(self._on_timer)
        except Exception:
            try:
                self._timer.timeout.callback.append(self._on_timer)  # legacy
            except Exception:
                pass
        return self._timer

    def _schedule_next(self, delay_seconds: int) -> None:
        self._cancel_timer()
        delay_seconds = max(0, delay_seconds)
        self._next_fire_at = int(time.time()) + delay_seconds
        timer = self._ensure_timer()
        if timer is None:
            return
        timer.start(max(1, delay_seconds * 1000), True)
        _log.get_logger().debug("TIMER armed: fires in %ss", delay_seconds)

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:  # pragma: no cover
                pass

    def _on_timer(self) -> None:
        log = _log.get_logger()
        # Re-entrancy guard.
        if self._in_flight is not None:
            log.debug("TIMER fired but update in flight — skipping")
            return
        if self._state in (ServiceState.STOPPED, ServiceState.SUSPENDED):
            log.debug("TIMER fired in state %s — skipping", self._state.name)
            return
        log.info("TIMER fired: launching scheduled update")
        self._run_update(commit=True, source="scheduled")

    def _start_probe_cycle(self) -> None:
        from twisted.internet import reactor  # type: ignore[import-not-found]

        def _try_probe():
            d = _net.probe_connectivity()

            def _on_probe(ok: bool):
                if ok and self._state == ServiceState.WAITING_FOR_NETWORK:
                    _log.get_logger().info("Connectivity restored; firing catch-up update")
                    self._transition(ServiceState.RUNNING)
                    self._run_update(commit=True)
                elif self._state == ServiceState.WAITING_FOR_NETWORK:
                    self._probe_handle = reactor.callLater(60, _try_probe)
                return ok

            d.addCallback(_on_probe)
            return d

        self._probe_handle = reactor.callLater(60, _try_probe)

    def _cancel_probe(self) -> None:
        if self._probe_handle is not None:
            try:
                self._probe_handle.cancel()
            except Exception:  # pragma: no cover
                pass
            self._probe_handle = None

    def _transition(self, new_state: ServiceState) -> None:
        if new_state != self._state:
            _log.get_logger().debug("State: %s → %s", self._state.name, new_state.name)
            self._state = new_state

    def _notify(self) -> None:
        for cb in list(self._notifiers):
            try:
                cb(self)
            except Exception:  # pragma: no cover — defensive
                pass


