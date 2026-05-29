"""Regression tests for the service lifecycle fixes (pre-release bug fixes).

Covers:
  * Strong-reference singleton survives GC (root cause of bugs #1/#2/#3/#9).
  * restart() cycles the service back to RUNNING (#6).
  * notify_config_changed() starts the service on first save when autostart is
    enabled (#1).
"""
from __future__ import annotations

import gc

import pytest

from noip import config as _cfg
from noip import network as _net
from noip import updater as _updater
from noip.updater import ServiceState, UpdaterService
from providers.base import ProviderResult, UpdateOutcome


@pytest.fixture
def fresh(monkeypatch):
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
    yield


def _stub_perform(monkeypatch, outcome=UpdateOutcome.OK_NOCHANGE):
    from twisted.internet import defer

    def fake_perform(provider, username, password, hostnames, user_agent):
        d = defer.Deferred()
        d.callback(ProviderResult(per_hostname={h: outcome for h in hostnames},
                                  detected_ip="1.2.3.4"))
        return d

    monkeypatch.setattr(_net, "perform_update", fake_perform)


def test_singleton_survives_gc(fresh):
    """instance() must return the same object even after the only local
    reference is dropped and a GC sweep runs."""
    first = UpdaterService.instance()
    ident = id(first)
    del first
    gc.collect()
    second = UpdaterService.instance()
    assert id(second) == ident


def test_restart_returns_to_running(fresh, monkeypatch):
    _stub_perform(monkeypatch)
    svc = UpdaterService.instance()
    monkeypatch.setattr(svc, "_schedule_next", lambda d: None)
    monkeypatch.setattr(svc, "_start_probe_cycle", lambda: None)
    svc.start()
    svc.shutdown()
    assert svc.state == ServiceState.STOPPED
    svc.restart()
    assert svc.state == ServiceState.RUNNING


def test_notify_config_changed_starts_when_autostart_on(fresh, monkeypatch):
    _stub_perform(monkeypatch)
    svc = UpdaterService.instance()
    monkeypatch.setattr(svc, "_schedule_next", lambda d: None)
    monkeypatch.setattr(svc, "_start_probe_cycle", lambda: None)
    assert svc.state == ServiceState.STOPPED
    svc.notify_config_changed()
    assert svc.state == ServiceState.RUNNING


def test_notify_config_changed_stops_when_autostart_off(fresh, monkeypatch):
    _stub_perform(monkeypatch)
    from Components.config import config  # type: ignore[import-not-found]
    svc = UpdaterService.instance()
    monkeypatch.setattr(svc, "_schedule_next", lambda d: None)
    monkeypatch.setattr(svc, "_start_probe_cycle", lambda: None)
    svc.start()
    assert svc.state == ServiceState.RUNNING
    config.plugins.noip.autostart.value = False
    svc.notify_config_changed()
    assert svc.state == ServiceState.STOPPED
