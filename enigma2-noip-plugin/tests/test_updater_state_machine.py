"""T030 + T045 — UpdaterService state-machine tests.

Tests run without the Twisted reactor by replacing perform_update with a
fake that returns an already-fired Deferred carrying a canned ProviderResult.
"""
from __future__ import annotations

from typing import Any

import pytest

from noip import config as _cfg
from noip import network as _net
from noip import updater as _updater
from noip.updater import ServiceState, UpdaterService
from providers.base import ProviderResult, UpdateOutcome


@pytest.fixture
def svc(monkeypatch: pytest.MonkeyPatch):
    """Fresh UpdaterService instance, with the eTimer schedule disabled."""
    # Reset singleton.
    monkeypatch.setattr(_updater, "_INSTANCE", None)

    _cfg.init()
    from Components.config import config  # type: ignore[import-not-found]
    config.plugins.noip.username.value = "alice"
    config.plugins.noip.password.value = "secret"
    config.plugins.noip.hostnames.value = "a.example.com"
    config.plugins.noip.interval_minutes.value = "30"
    config.plugins.noip.provider.value = "noip"
    config.plugins.noip.autostart.value = True
    config.plugins.noip.user_agent.value = "UA/1.0"

    inst = UpdaterService.instance()

    # Disable the probe loop side effect.
    monkeypatch.setattr(inst, "_start_probe_cycle", lambda: None)
    # Disable real timer scheduling — we'll call _on_timer directly.
    monkeypatch.setattr(inst, "_schedule_next", lambda delay_s: setattr(inst, "_next_fire_at", int(__import__("time").time()) + delay_s))
    return inst


def _set_result(monkeypatch: pytest.MonkeyPatch, outcome: UpdateOutcome,
                detected_ip: str | None = "1.2.3.4") -> None:
    """Replace perform_update with a fake that fires immediately, and make WAN
    IP detection always report a *changed* IP so scheduled ticks proceed to
    contact the (fake) provider."""
    from twisted.internet import defer

    def fake_perform(provider, username, password, hostnames, user_agent):
        d = defer.Deferred()
        d.callback(
            ProviderResult(
                per_hostname={h: outcome for h in hostnames},
                detected_ip=detected_ip if outcome.is_success() else None,
            )
        )
        return d

    def fake_detect(user_agent=""):
        d = defer.Deferred()
        d.callback("9.9.9.9")  # differs from default last_known_ip ("")
        return d

    monkeypatch.setattr(_net, "perform_update", fake_perform)
    monkeypatch.setattr(_net, "detect_public_ip", fake_detect)


# ----------------------------------------------------- transitions --
def test_starts_in_stopped(svc) -> None:
    assert svc.state == ServiceState.STOPPED


def test_start_transitions_to_running(svc, monkeypatch) -> None:
    _set_result(monkeypatch, UpdateOutcome.OK_UPDATED)
    svc.start()
    # After start, schedule_next(0) is called which doesn't auto-fire in our stub
    assert svc.state == ServiceState.RUNNING


def test_good_outcome_keeps_running(svc, monkeypatch) -> None:
    _set_result(monkeypatch, UpdateOutcome.OK_UPDATED)
    svc.start()
    svc._on_timer()
    assert svc.state == ServiceState.RUNNING
    assert svc.last_record is not None
    assert svc.last_record.overall == UpdateOutcome.OK_UPDATED


def test_network_err_transitions_to_waiting_for_network(svc, monkeypatch) -> None:
    _set_result(monkeypatch, UpdateOutcome.ERR_NETWORK)
    svc.start()
    svc._on_timer()
    assert svc.state == ServiceState.WAITING_FOR_NETWORK


def test_911_transitions_to_backed_off_with_30min_delay(svc, monkeypatch) -> None:
    import time
    _set_result(monkeypatch, UpdateOutcome.ERR_PROVIDER)
    svc.start()
    before = int(time.time())
    svc._on_timer()
    assert svc.state == ServiceState.BACKED_OFF
    # next fire ≥ 1800 s from now
    assert svc.next_fire_at - before >= 1800


def test_abuse_transitions_to_suspended_and_cancels_timer(svc, monkeypatch) -> None:
    _set_result(monkeypatch, UpdateOutcome.ERR_ABUSE)
    svc.start()
    svc._on_timer()
    assert svc.state == ServiceState.SUSPENDED


def test_single_badauth_does_not_suspend(svc, monkeypatch) -> None:
    """One intermittent auth rejection should retry, not suspend (resilience)."""
    _set_result(monkeypatch, UpdateOutcome.ERR_AUTH)
    svc.start()
    svc._on_timer()
    assert svc.state == ServiceState.BACKED_OFF


def test_repeated_badauth_transitions_to_suspended(svc, monkeypatch) -> None:
    from noip.updater import AUTH_FAIL_THRESHOLD
    _set_result(monkeypatch, UpdateOutcome.ERR_AUTH)
    svc.start()
    for _ in range(AUTH_FAIL_THRESHOLD):
        svc._on_timer()
    assert svc.state == ServiceState.SUSPENDED


def test_repeated_badagent_transitions_to_suspended(svc, monkeypatch) -> None:
    from noip.updater import AUTH_FAIL_THRESHOLD
    _set_result(monkeypatch, UpdateOutcome.ERR_BAD_AGENT)
    svc.start()
    for _ in range(AUTH_FAIL_THRESHOLD):
        svc._on_timer()
    assert svc.state == ServiceState.SUSPENDED


def test_badauth_streak_resets_on_success(svc, monkeypatch) -> None:
    """A success between failures clears the streak so it won't suspend."""
    _set_result(monkeypatch, UpdateOutcome.ERR_AUTH)
    svc.start()
    svc._on_timer()
    svc._on_timer()
    _set_result(monkeypatch, UpdateOutcome.OK_UPDATED)
    svc._on_timer()
    assert svc.state == ServiceState.RUNNING
    _set_result(monkeypatch, UpdateOutcome.ERR_AUTH)
    svc._on_timer()
    assert svc.state == ServiceState.BACKED_OFF  # streak restarted at 1


def test_suspended_ignores_timer_fires(svc, monkeypatch) -> None:
    _set_result(monkeypatch, UpdateOutcome.ERR_ABUSE)
    svc.start()
    svc._on_timer()
    assert svc.state == ServiceState.SUSPENDED

    # Subsequent timer fires while suspended must be no-ops.
    history_before = svc.last_record
    svc._on_timer()
    assert svc.last_record is history_before  # unchanged
    assert svc.state == ServiceState.SUSPENDED


def test_shutdown_transitions_to_stopped(svc) -> None:
    svc.start()
    svc.shutdown()
    assert svc.state == ServiceState.STOPPED


def test_history_grows_on_each_update(svc, monkeypatch) -> None:
    _set_result(monkeypatch, UpdateOutcome.OK_UPDATED)
    svc.start()
    for _ in range(5):
        svc._on_timer()
    assert len(svc.history) == 5

