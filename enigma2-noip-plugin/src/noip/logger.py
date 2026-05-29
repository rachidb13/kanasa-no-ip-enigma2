"""T015 — logging facility for the No-IP plugin.

Constitution §Technical Constraints: no print(); routed through logging.
Constitution §III: rotation cap protects /tmp tmpfs.
FR-020: log file at /tmp/noip.log.
FR-021: password redaction at all log levels (defence in depth).
"""
from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler

__all__ = [
    "get_logger",
    "set_debug",
    "set_redaction_password",
    "LOG_PATH",
    "RedactionFilter",
]

LOG_PATH = "/tmp/noip.log"
LOG_NAME = "enigma2-noip"
_MAX_BYTES = 256 * 1024
_BACKUP_COUNT = 1
_REDACTED = "***"

_LOGGER: logging.Logger | None = None
_REDACTION_FILTER: "RedactionFilter | None" = None


class RedactionFilter(logging.Filter):
    """Scrub the configured password and any Authorization-header value."""

    def __init__(self) -> None:
        super().__init__()
        self._password: str = ""
        # Match "Authorization: Basic <token>" — strip the token.
        self._auth_re = re.compile(r"(Authorization:\s*Basic\s+)\S+", re.IGNORECASE)

    def set_password(self, password: str) -> None:
        self._password = password or ""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:  # pragma: no cover — defensive
            return True
        original = msg
        if self._password and self._password in msg:
            msg = msg.replace(self._password, _REDACTED)
        msg = self._auth_re.sub(r"\1***", msg)
        if msg != original:
            record.msg = msg
            record.args = ()
        return True


def _build_logger() -> logging.Logger:
    global _REDACTION_FILTER
    log = logging.getLogger(LOG_NAME)
    log.handlers.clear()
    log.setLevel(logging.INFO)
    handler = RotatingFileHandler(
        LOG_PATH, maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s",
                          datefmt="%Y-%m-%d %H:%M:%S")
    )
    _REDACTION_FILTER = RedactionFilter()
    handler.addFilter(_REDACTION_FILTER)
    log.addHandler(handler)
    log.propagate = False
    return log


def get_logger() -> logging.Logger:
    """Return the singleton plugin logger, creating it on first call."""
    global _LOGGER
    if _LOGGER is None:
        _LOGGER = _build_logger()
    return _LOGGER


def set_debug(enabled: bool) -> None:
    """Toggle DEBUG level on the plugin logger (FR-021)."""
    log = get_logger()
    log.setLevel(logging.DEBUG if enabled else logging.INFO)


def set_redaction_password(password: str) -> None:
    """Update the password value that the RedactionFilter scrubs (FR-021)."""
    get_logger()  # ensure filter exists
    if _REDACTION_FILTER is not None:
        _REDACTION_FILTER.set_password(password)

