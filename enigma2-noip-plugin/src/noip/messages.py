"""noip.messages — outcome → human-readable string mapping (FR-022, SC-009).

Lives in the noip/ domain layer (not ui/) so the updater can use it without
violating the one-way noip→ui dependency rule (Constitution §VII).

UI code re-exports from here via ui.messages for backwards-compatibility
of import paths.
"""
from __future__ import annotations

from providers.base import UpdateOutcome

__all__ = [
    "outcome_to_message",
    "outcome_to_short_label",
    "OUTCOME_MESSAGES",
    "OUTCOME_SHORT",
]


def _(s: str) -> str:
    """gettext placeholder; real binding happens at plugin load."""
    return s


OUTCOME_MESSAGES: dict[UpdateOutcome, str] = {
    UpdateOutcome.OK_UPDATED:    _("Update successful"),
    UpdateOutcome.OK_NOCHANGE:   _("Already up to date"),
    UpdateOutcome.ERR_AUTH:      _("Authentication failed — check your No-IP credentials"),
    UpdateOutcome.ERR_BAD_AGENT: _("User-Agent rejected by No-IP — edit User-Agent in Setup"),
    UpdateOutcome.ERR_NOHOST:    _("Hostname not found on your No-IP account"),
    UpdateOutcome.ERR_PROVIDER:  _("No-IP service is temporarily unavailable"),
    UpdateOutcome.ERR_ABUSE:     _("Account flagged by No-IP — contact support"),
    UpdateOutcome.ERR_NETWORK:   _("No internet connection — retrying"),
    UpdateOutcome.ERR_UNKNOWN:   _("Update failed — see log"),
}

OUTCOME_SHORT: dict[UpdateOutcome, str] = {
    UpdateOutcome.OK_UPDATED:    _("OK"),
    UpdateOutcome.OK_NOCHANGE:   _("OK"),
    UpdateOutcome.ERR_AUTH:      _("Auth"),
    UpdateOutcome.ERR_BAD_AGENT: _("Agent"),
    UpdateOutcome.ERR_NOHOST:    _("NoHost"),
    UpdateOutcome.ERR_PROVIDER:  _("Outage"),
    UpdateOutcome.ERR_ABUSE:     _("Abuse"),
    UpdateOutcome.ERR_NETWORK:   _("Network"),
    UpdateOutcome.ERR_UNKNOWN:   _("Error"),
}


def outcome_to_message(outcome: UpdateOutcome) -> str:
    return OUTCOME_MESSAGES.get(outcome, _("Unknown outcome"))


def outcome_to_short_label(outcome: UpdateOutcome) -> str:
    return OUTCOME_SHORT.get(outcome, _("?"))

