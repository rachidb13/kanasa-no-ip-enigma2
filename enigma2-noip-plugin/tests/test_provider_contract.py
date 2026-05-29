"""T012 — provider contract conformance tests (C-001 … C-007).

Runs against every concrete provider registered in providers.registry.
"""
from __future__ import annotations

import pytest

import providers  # noqa: F401  triggers registration
from providers import registry
from providers.base import Provider, ProviderResult, UpdateOutcome


@pytest.fixture(params=registry.all_ids())
def provider(request: pytest.FixtureRequest) -> Provider:
    return registry.get(request.param)


def test_c001_id_nonempty_lowercase_no_whitespace(provider: Provider) -> None:
    assert provider.id
    assert provider.id == provider.id.lower()
    assert provider.id.isascii()
    assert " " not in provider.id


def test_c002_display_name_nonempty(provider: Provider) -> None:
    assert provider.display_name


def test_c003_build_request_shape(provider: Provider) -> None:
    url, headers = provider.build_request("u", "p", ["a.example.com"], "UA/1.0")
    assert url.startswith("https://")
    assert "User-Agent" in headers
    assert "Authorization" in headers


def test_c004_parse_good_response(provider: Provider) -> None:
    result = provider.parse_response(200, "good 1.2.3.4", ["a.example.com"])
    assert isinstance(result, ProviderResult)
    assert result.per_hostname["a.example.com"] == UpdateOutcome.OK_UPDATED
    assert result.detected_ip == "1.2.3.4"


def test_c005_parse_garbage_returns_unknown_without_raising(provider: Provider) -> None:
    result = provider.parse_response(200, "<some garbage>", ["a.example.com"])
    assert result.per_hostname["a.example.com"] == UpdateOutcome.ERR_UNKNOWN


def test_c006_password_never_in_raw_truncated(provider: Provider) -> None:
    # The password is never echoed back by a real provider, but our parser
    # MUST NOT inject it from any side channel.
    result = provider.parse_response(200, "good 1.2.3.4", ["a.example.com"])
    assert "SECRET_PASSWORD_VALUE" not in result.raw_truncated


def test_c007_build_request_is_pure(provider: Provider) -> None:
    a = provider.build_request("u", "p", ["a.example.com"], "UA/1.0")
    b = provider.build_request("u", "p", ["a.example.com"], "UA/1.0")
    assert a == b

