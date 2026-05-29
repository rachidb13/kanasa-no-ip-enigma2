"""T029 — tests for the back-off policy (research.md R-004)."""
from __future__ import annotations

from noip.network import compute_next_delay
from providers.base import UpdateOutcome


def test_success_resets_to_configured_interval() -> None:
    assert compute_next_delay(UpdateOutcome.OK_UPDATED, attempt=3, configured_interval_s=1800) == 1800
    assert compute_next_delay(UpdateOutcome.OK_NOCHANGE, attempt=5, configured_interval_s=900) == 900


def test_transport_error_exponential() -> None:
    # 30, 60, 120, 240, ... capped at 3600
    cfg = 1800
    seq = [compute_next_delay(UpdateOutcome.ERR_NETWORK, n, cfg) for n in range(1, 9)]
    assert seq == [30, 60, 120, 240, 480, 960, 1920, 3600]


def test_transport_error_capped_at_one_hour() -> None:
    cfg = 1800
    assert compute_next_delay(UpdateOutcome.ERR_NETWORK, 100, cfg) == 3600


def test_provider_911_flat_30_minutes() -> None:
    assert compute_next_delay(UpdateOutcome.ERR_PROVIDER, 1, 1800) == 1800
    assert compute_next_delay(UpdateOutcome.ERR_PROVIDER, 99, 60) == 1800


def test_abuse_returns_none_paused() -> None:
    assert compute_next_delay(UpdateOutcome.ERR_ABUSE, 1, 1800) is None


def test_badauth_returns_none_paused() -> None:
    assert compute_next_delay(UpdateOutcome.ERR_AUTH, 1, 1800) is None


def test_badagent_returns_none_paused() -> None:
    assert compute_next_delay(UpdateOutcome.ERR_BAD_AGENT, 1, 1800) is None


def test_nohost_does_not_block_service_wide_schedule() -> None:
    # Per-hostname fatal failure still allows the service to run on schedule.
    assert compute_next_delay(UpdateOutcome.ERR_NOHOST, 1, 1800) == 1800


def test_unknown_uses_transport_back_off() -> None:
    assert compute_next_delay(UpdateOutcome.ERR_UNKNOWN, 1, 1800) == 30
    assert compute_next_delay(UpdateOutcome.ERR_UNKNOWN, 3, 1800) == 120

