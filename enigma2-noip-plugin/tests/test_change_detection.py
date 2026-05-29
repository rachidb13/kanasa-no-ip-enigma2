"""Change-detection (No-IP-DUC-style) behaviour for scheduled updates.

Scheduled ticks must detect the WAN IP first and only contact No-IP when the
IP changed (or a keep-alive is due). Manual updates always force a send.
"""
from __future__ import annotations

import pytest

from noip import config as _cfg
from noip import network as _net
from noip import updater as _updater
from noip.updater import ServiceState, UpdaterService
from providers.base import ProviderResult, UpdateOutcome


@pytest.fixture
def svc(monkeypatch):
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
    config.plugins.noip.last_known_ip.value = "1.2.3.4"
    config.plugins.noip.last_update_ts.value = str(2_000_000_000)  # recent → no keep-alive

    inst = UpdaterService.instance()
    monkeypatch.setattr(inst, "_start_probe_cycle", lambda: None)
    monkeypatch.setattr(inst, "_schedule_next",
                        lambda d: setattr(inst, "_next_fire_at", 0))
    return inst


def _stub(monkeypatch, *, detected_ip, calls):
    from twisted.internet import defer

    def fake_detect(user_agent=""):
        d = defer.Deferred()
        d.callback(detected_ip)
        return d

    def fake_perform(provider, username, password, hostnames, user_agent):
        calls.append(hostnames)
        d = defer.Deferred()
        d.callback(ProviderResult(per_hostname={h: UpdateOutcome.OK_UPDATED for h in hostnames},
                                  detected_ip="5.6.7.8"))
        return d

    monkeypatch.setattr(_net, "detect_public_ip", fake_detect)
    monkeypatch.setattr(_net, "perform_update", fake_perform)


def test_scheduled_skips_when_ip_unchanged(svc, monkeypatch):
    """Same WAN IP + keep-alive not due → No-IP is NOT contacted."""
    calls = []
    _stub(monkeypatch, detected_ip="1.2.3.4", calls=calls)
    # Pretend the keep-alive timer is fresh so it's not due.
    monkeypatch.setattr(svc, "_force_update_due", lambda: False)
    svc.start()
    svc._on_timer()
    assert calls == []  # provider never contacted
    assert svc.state == ServiceState.RUNNING
    assert svc.last_record is not None
    assert svc.last_record.overall == UpdateOutcome.OK_NOCHANGE
    assert svc.last_record.contacted_provider is False


def test_scheduled_updates_when_ip_changed(svc, monkeypatch):
    calls = []
    _stub(monkeypatch, detected_ip="9.9.9.9", calls=calls)
    monkeypatch.setattr(svc, "_force_update_due", lambda: False)
    svc.start()
    svc._on_timer()
    assert len(calls) == 1  # provider WAS contacted
    assert svc.last_record.contacted_provider is True


def test_scheduled_forces_when_keepalive_due(svc, monkeypatch):
    """Same IP but keep-alive due → contact No-IP anyway."""
    calls = []
    _stub(monkeypatch, detected_ip="1.2.3.4", calls=calls)
    monkeypatch.setattr(svc, "_force_update_due", lambda: True)
    svc.start()
    svc._on_timer()
    assert len(calls) == 1


def test_manual_always_forces(svc, monkeypatch):
    """Manual Update Now forces a send even if the IP is unchanged."""
    calls = []
    _stub(monkeypatch, detected_ip="1.2.3.4", calls=calls)
    monkeypatch.setattr(svc, "_force_update_due", lambda: False)
    svc.start()
    svc.request_update_now()
    assert len(calls) == 1


def test_detection_failure_falls_back_to_provider(svc, monkeypatch):
    """If WAN IP detection fails, contact No-IP directly (it determines real
    connectivity) instead of declaring 'no internet'."""
    calls = []
    _stub(monkeypatch, detected_ip=None, calls=calls)
    svc.start()
    svc._on_timer()
    assert len(calls) == 1  # fell back to contacting the provider
    assert svc.state == ServiceState.RUNNING
    assert svc.last_record.overall == UpdateOutcome.OK_UPDATED


def test_force_update_due_logic(svc):
    import time
    from noip.updater import FORCE_UPDATE_INTERVAL_S
    from Components.config import config  # type: ignore[import-not-found]
    config.plugins.noip.last_update_ts.value = str(int(time.time()))
    assert svc._force_update_due() is False
    config.plugins.noip.last_update_ts.value = str(int(time.time()) - FORCE_UPDATE_INTERVAL_S - 10)
    assert svc._force_update_due() is True
    config.plugins.noip.last_update_ts.value = "0"
    assert svc._force_update_due() is True
