"""T020 — tests for the pure request builder in noip.network."""
from __future__ import annotations

import base64

from noip.network import build_request_payload
from providers.noip import NoIPProvider


def test_single_hostname_url() -> None:
    url, headers = build_request_payload(
        NoIPProvider(), "u", "p", ["a.example.com"], "UA/1.0"
    )
    assert url.startswith("https://dynupdate.no-ip.com/nic/update?hostname=")
    assert "a.example.com" in url
    assert headers["User-Agent"] == "UA/1.0"


def test_multiple_hostnames_url_encoded() -> None:
    url, _ = build_request_payload(
        NoIPProvider(), "u", "p", ["a.example.com", "b.example.com"], "UA"
    )
    assert "a.example.com%2Cb.example.com" in url


def test_basic_auth_with_special_chars() -> None:
    _, headers = build_request_payload(
        NoIPProvider(), "user@example.com", "p:w@rd", ["a.example.com"], "UA"
    )
    expected = "Basic " + base64.b64encode(b"user@example.com:p:w@rd").decode("ascii")
    assert headers["Authorization"] == expected


def test_pure_deterministic() -> None:
    a = build_request_payload(NoIPProvider(), "u", "p", ["a.example.com"], "UA")
    b = build_request_payload(NoIPProvider(), "u", "p", ["a.example.com"], "UA")
    assert a == b

