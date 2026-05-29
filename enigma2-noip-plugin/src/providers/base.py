"""T016 — abstract Provider contract + UpdateOutcome enum.

See contracts/provider-interface.md and data-model.md for the canonical
specification. This module is the seam that satisfies FR-023 (extensibility).

Constitution §VII: declared __all__; pure-function design; no Enigma2 imports.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Sequence

__all__ = ["UpdateOutcome", "ProviderResult", "Provider"]


class UpdateOutcome(Enum):
    """Stable internal outcome enum (data-model.md §Enum: UpdateOutcome).

    UI code MUST translate these via ui.messages — never display values
    directly (FR-022, SC-009).
    """

    OK_UPDATED = "ok_updated"
    OK_NOCHANGE = "ok_nochange"
    ERR_AUTH = "err_auth"
    ERR_BAD_AGENT = "err_bad_agent"
    ERR_NOHOST = "err_nohost"
    ERR_PROVIDER = "err_provider"
    ERR_ABUSE = "err_abuse"
    ERR_NETWORK = "err_network"
    ERR_UNKNOWN = "err_unknown"

    def is_success(self) -> bool:
        return self in (UpdateOutcome.OK_UPDATED, UpdateOutcome.OK_NOCHANGE)

    def is_fatal_for_account(self) -> bool:
        """Returns True if no further retries should occur until user action."""
        return self in (
            UpdateOutcome.ERR_AUTH,
            UpdateOutcome.ERR_BAD_AGENT,
            UpdateOutcome.ERR_ABUSE,
        )

    def is_fatal_for_hostname(self) -> bool:
        return self in (UpdateOutcome.ERR_NOHOST,)


@dataclass(frozen=True)
class ProviderResult:
    """Provider-agnostic representation of one update attempt's outcome.

    Producers MUST NOT include the user's password in any field (FR-021).
    """

    per_hostname: dict[str, UpdateOutcome]
    detected_ip: str | None = None
    retry_after_seconds: int | None = None
    raw_truncated: str = ""

    def overall(self) -> UpdateOutcome:
        """Reduce per-hostname outcomes to a single dominant outcome."""
        if not self.per_hostname:
            return UpdateOutcome.ERR_UNKNOWN
        outcomes = list(self.per_hostname.values())
        # Fatal account-wide wins
        for o in outcomes:
            if o.is_fatal_for_account():
                return o
        # Provider-wide wins next
        if UpdateOutcome.ERR_PROVIDER in outcomes:
            return UpdateOutcome.ERR_PROVIDER
        if UpdateOutcome.ERR_NETWORK in outcomes:
            return UpdateOutcome.ERR_NETWORK
        # All success
        if all(o.is_success() for o in outcomes):
            # Prefer OK_UPDATED if any actually changed
            if UpdateOutcome.OK_UPDATED in outcomes:
                return UpdateOutcome.OK_UPDATED
            return UpdateOutcome.OK_NOCHANGE
        # Mixed but only per-hostname failures
        return outcomes[0]


class Provider:
    """Abstract DDNS provider. See contracts/provider-interface.md."""

    id: str = ""
    display_name: str = ""
    default_user_agent: str = ""

    def build_request(
        self,
        username: str,
        password: str,
        hostnames: Sequence[str],
        user_agent: str,
    ) -> tuple[str, dict[str, str]]:
        raise NotImplementedError

    def parse_response(
        self,
        http_status: int,
        body_text: str,
        targeted_hostnames: Sequence[str],
    ) -> ProviderResult:
        raise NotImplementedError

