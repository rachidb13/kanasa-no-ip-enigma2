"""T009 — tests for noip.validators."""
from __future__ import annotations

import pytest

from noip.validators import (
    ValidationError,
    clamp_interval,
    parse_hostname_list,
    validate_hostname,
    validate_hostname_list,
    validate_password,
    validate_user_agent,
    validate_username,
)


# ---------------------------------------------------------------- username --
class TestValidateUsername:
    def test_accepts_simple(self) -> None:
        assert validate_username("alice") == "alice"

    def test_trims_whitespace(self) -> None:
        assert validate_username("  alice  ") == "alice"

    def test_rejects_empty(self) -> None:
        with pytest.raises(ValidationError):
            validate_username("")

    def test_rejects_whitespace_only(self) -> None:
        with pytest.raises(ValidationError):
            validate_username("   ")

    def test_rejects_too_long(self) -> None:
        with pytest.raises(ValidationError):
            validate_username("x" * 101)


# ---------------------------------------------------------------- password --
class TestValidatePassword:
    def test_accepts_simple(self) -> None:
        assert validate_password("secret") == "secret"

    def test_preserves_inner_whitespace(self) -> None:
        assert validate_password("my pass word") == "my pass word"

    def test_trims_outer_whitespace(self) -> None:
        # Edge case in spec.md: "Leading/trailing whitespace trimmed; inside preserved"
        assert validate_password("  pass word  ") == "pass word"

    def test_rejects_empty(self) -> None:
        with pytest.raises(ValidationError):
            validate_password("")


# ---------------------------------------------------------------- hostname --
class TestValidateHostname:
    @pytest.mark.parametrize("name", [
        "a.example.com",
        "myhome.ddns.net",
        "office.hopto.org",
        "sub.host.example.co.uk",
        "h-1.example.com",
        "1.example.com",
    ])
    def test_accepts_valid(self, name: str) -> None:
        assert validate_hostname(name) == name.lower()

    @pytest.mark.parametrize("name", [
        "",
        "no-tld",            # single-label rejected
        "localhost",         # single label
        "bad host.com",      # whitespace inside
        "UPPER.example.com",  # accepted but lowercased — handled separately
        "-leading.dash.com",
        "trailing-.dash.com",
        "a..b.com",
    ])
    def test_rejects_invalid(self, name: str) -> None:
        if name == "UPPER.example.com":
            # Accepted but lowercased
            assert validate_hostname(name) == "upper.example.com"
        else:
            with pytest.raises(ValidationError):
                validate_hostname(name)

    def test_rejects_too_long(self) -> None:
        long = "a" * 250 + ".com"
        with pytest.raises(ValidationError):
            validate_hostname(long)


# ----------------------------------------------------------- hostname list --
class TestValidateHostnameList:
    def test_single(self) -> None:
        assert validate_hostname_list("a.example.com") == ["a.example.com"]

    def test_multiple_csv(self) -> None:
        result = validate_hostname_list("a.example.com,b.example.com,c.example.com")
        assert result == ["a.example.com", "b.example.com", "c.example.com"]

    def test_tolerates_whitespace(self) -> None:
        result = validate_hostname_list(" a.example.com , b.example.com  ,c.example.com ")
        assert result == ["a.example.com", "b.example.com", "c.example.com"]

    def test_dedups_preserving_order(self) -> None:
        result = validate_hostname_list("a.example.com,b.example.com,a.example.com")
        assert result == ["a.example.com", "b.example.com"]

    def test_accepts_50(self) -> None:
        names = [f"h{i}.example.com" for i in range(50)]
        result = validate_hostname_list(",".join(names))
        assert len(result) == 50

    def test_rejects_51(self) -> None:
        names = [f"h{i}.example.com" for i in range(51)]
        with pytest.raises(ValidationError):
            validate_hostname_list(",".join(names))

    def test_rejects_empty_list(self) -> None:
        with pytest.raises(ValidationError):
            validate_hostname_list("")

    def test_aggregate_error_names_bad_hostname(self) -> None:
        with pytest.raises(ValidationError) as exc:
            validate_hostname_list("good.example.com,bad host.com,also-good.example.com")
        assert "bad host.com" in str(exc.value)


class TestParseHostnameList:
    def test_returns_empty_on_blank(self) -> None:
        assert parse_hostname_list("") == []
        assert parse_hostname_list("   ") == []

    def test_splits_and_strips(self) -> None:
        assert parse_hostname_list(" a , b ,c") == ["a", "b", "c"]


# ----------------------------------------------------------- interval clamp --
class TestClampInterval:
    @pytest.mark.parametrize("inp,expected", [
        (0, 1),
        (-5, 1),
        (1, 1),
        (30, 30),
        (1440, 1440),
        (10000, 1440),
    ])
    def test_clamps(self, inp: int, expected: int) -> None:
        assert clamp_interval(inp) == expected


# ----------------------------------------------------------- user_agent ----
class TestValidateUserAgent:
    def test_accepts_default(self) -> None:
        ua = "Enigma2-NoIP-Plugin/1.0 (contact@example.com)"
        assert validate_user_agent(ua) == ua

    def test_rejects_empty(self) -> None:
        with pytest.raises(ValidationError):
            validate_user_agent("")

    def test_rejects_too_short(self) -> None:
        with pytest.raises(ValidationError):
            validate_user_agent("ua")

