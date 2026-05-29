"""T031 — single-flight guarantee (FR-014)."""
from __future__ import annotations

import pytest

from noip import config as _cfg
from noip import network as _net
from noip import updater as _updater
from noip.updater import UpdaterService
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
    config.plugins.noip.user_agent.value = "UA/1.0"

    inst = UpdaterService.instance()
    monkeypatch.setattr(inst, "_start_probe_cycle", lambda: None)
    monkeypatch.setattr(inst, "_schedule_next", lambda delay_s: None)
    return inst


def test_concurrent_request_returns_same_deferred(svc, monkeypatch) -> None:
    """Two concurrent request_update_now calls return the same Deferred,
    proving no second HTTP request is started."""
    from twisted.internet import defer

    call_count = {"n": 0}
    pending: list[defer.Deferred] = []

    def fake_perform(*a, **kw):
        call_count["n"] += 1
        d = defer.Deferred()
        pending.append(d)
        return d  # NOT yet fired

    monkeypatch.setattr(_net, "perform_update", fake_perform)

    d1 = svc.request_update_now()
    d2 = svc.request_update_now()
    assert d1 is d2
    assert call_count["n"] == 1

    # Complete the request — single-flight slot should free
    pending[0].callback(
        ProviderResult(per_hostname={"a.example.com": UpdateOutcome.OK_UPDATED},
                       detected_ip="1.2.3.4")
    )

    # A fresh call should now start a second request
    d3 = svc.request_update_now()
    assert call_count["n"] == 2
    assert d3 is not d1

