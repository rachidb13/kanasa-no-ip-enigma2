"""ui.messages — thin re-export of noip.messages for UI imports.

The canonical mapping lives in noip.messages (domain layer) so the updater
can use it without violating the one-way noip→ui dependency rule
(Constitution §VII).
"""
from __future__ import annotations

from noip.messages import (
    OUTCOME_MESSAGES,
    OUTCOME_SHORT,
    outcome_to_message,
    outcome_to_short_label,
)

__all__ = [
    "outcome_to_message",
    "outcome_to_short_label",
    "OUTCOME_MESSAGES",
    "OUTCOME_SHORT",
]
