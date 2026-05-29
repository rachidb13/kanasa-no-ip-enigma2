"""T044 — message-mapping tests (FR-022, SC-009)."""
from __future__ import annotations

from providers.base import UpdateOutcome
from ui.messages import OUTCOME_MESSAGES, outcome_to_message

# Raw provider tokens that MUST NEVER appear in user-facing strings.
_RAW_TOKENS = ["badauth", "badagent", "nohost", "notfqdn", "911", "abuse", "!donator"]


def test_every_outcome_has_a_message() -> None:
    for outcome in UpdateOutcome:
        msg = outcome_to_message(outcome)
        assert msg
        assert isinstance(msg, str)
        assert len(msg) > 0


def test_no_raw_provider_tokens_in_any_message() -> None:
    for outcome, msg in OUTCOME_MESSAGES.items():
        lowered = msg.lower()
        for token in _RAW_TOKENS:
            assert token not in lowered, (
                f"Raw token {token!r} leaked into message for {outcome}: {msg!r}"
            )


def test_messages_are_distinguishable() -> None:
    """Different outcomes should produce different user messages
    (otherwise the user cannot tell them apart)."""
    distinct = {outcome_to_message(o) for o in UpdateOutcome}
    assert len(distinct) == len(list(UpdateOutcome))

