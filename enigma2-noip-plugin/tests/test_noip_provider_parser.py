"""T019 — tests for providers.noip parser (fixtures T-NIP-01 … T-NIP-11)."""
from __future__ import annotations

import base64

from providers.base import UpdateOutcome
from providers.noip import NoIPProvider


def _p() -> NoIPProvider:
    return NoIPProvider()


# ----------------------------------------------------------- build_request --
class TestBuildRequest:
    def test_url_is_https_and_targets_noip_endpoint(self) -> None:
        url, _ = _p().build_request("alice", "secret", ["a.example.com"], "UA/1.0")
        assert url.startswith("https://dynupdate.no-ip.com/nic/update")
        assert "hostname=a.example.com" in url

    def test_authorization_header_is_basic(self) -> None:
        _, headers = _p().build_request("alice", "secret", ["a.example.com"], "UA/1.0")
        expected = "Basic " + base64.b64encode(b"alice:secret").decode("ascii")
        assert headers["Authorization"] == expected

    def test_user_agent_header_passed_through(self) -> None:
        _, headers = _p().build_request(
            "alice", "secret", ["a.example.com"], "Enigma2-NoIP-Plugin/1.0"
        )
        assert headers["User-Agent"] == "Enigma2-NoIP-Plugin/1.0"

    def test_url_encodes_comma_separated_hostnames(self) -> None:
        url, _ = _p().build_request(
            "u", "p", ["a.example.com", "b.example.com"], "UA"
        )
        # Comma between hostnames must be URL-encoded.
        assert "a.example.com%2Cb.example.com" in url

    def test_credentials_with_special_chars(self) -> None:
        _, headers = _p().build_request("a:b@c", "p word", ["a.example.com"], "UA")
        expected = "Basic " + base64.b64encode(b"a:b@c:p word").decode("ascii")
        assert headers["Authorization"] == expected


# ----------------------------------------------------------- parse_response --
class TestParseResponseFixtures:
    def test_t_nip_01_good(self) -> None:
        r = _p().parse_response(200, "good 1.2.3.4", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.OK_UPDATED
        assert r.detected_ip == "1.2.3.4"

    def test_t_nip_02_nochg(self) -> None:
        r = _p().parse_response(200, "nochg 1.2.3.4", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.OK_NOCHANGE
        assert r.detected_ip == "1.2.3.4"

    def test_t_nip_03_nohost(self) -> None:
        r = _p().parse_response(200, "nohost", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.ERR_NOHOST

    def test_t_nip_04_badauth(self) -> None:
        r = _p().parse_response(200, "badauth", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.ERR_AUTH

    def test_t_nip_05_911(self) -> None:
        r = _p().parse_response(200, "911", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.ERR_PROVIDER
        assert (r.retry_after_seconds or 0) >= 1800

    def test_t_nip_06_abuse(self) -> None:
        r = _p().parse_response(200, "abuse", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.ERR_ABUSE

    def test_t_nip_07_http_401(self) -> None:
        r = _p().parse_response(401, "", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.ERR_AUTH

    def test_t_nip_08_http_500(self) -> None:
        r = _p().parse_response(500, "", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.ERR_PROVIDER

    def test_t_nip_09_unknown_token(self) -> None:
        r = _p().parse_response(200, "xyzzy", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.ERR_UNKNOWN

    def test_t_nip_10_multi_line_mixed(self) -> None:
        hosts = ["a.example.com", "b.example.com", "c.example.com"]
        body = "good 1.2.3.4\nnochg 1.2.3.4\nnohost"
        r = _p().parse_response(200, body, hosts)
        assert r.per_hostname["a.example.com"] == UpdateOutcome.OK_UPDATED
        assert r.per_hostname["b.example.com"] == UpdateOutcome.OK_NOCHANGE
        assert r.per_hostname["c.example.com"] == UpdateOutcome.ERR_NOHOST
        assert r.detected_ip == "1.2.3.4"

    def test_t_nip_11_badagent(self) -> None:
        r = _p().parse_response(200, "badagent", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.ERR_BAD_AGENT


class TestParserDefenceInDepth:
    def test_password_not_leaked_into_raw(self) -> None:
        r = _p().parse_response(200, "good 1.2.3.4", ["a.example.com"])
        assert "SECRET_PASSWORD_VALUE" not in r.raw_truncated

    def test_429_treated_as_provider_outage(self) -> None:
        r = _p().parse_response(429, "", ["a.example.com"])
        assert r.per_hostname["a.example.com"] == UpdateOutcome.ERR_PROVIDER

    def test_line_count_mismatch_falls_back_to_unknown(self) -> None:
        # 3 hostnames but only 1 line back → all unknown (defensive)
        hosts = ["a.example.com", "b.example.com", "c.example.com"]
        r = _p().parse_response(200, "good 1.2.3.4", hosts)
        assert all(o == UpdateOutcome.ERR_UNKNOWN for o in r.per_hostname.values())

    def test_raw_truncated_to_512_bytes(self) -> None:
        body = "x" * 2000
        r = _p().parse_response(200, body, ["a.example.com"])
        assert len(r.raw_truncated) <= 512

