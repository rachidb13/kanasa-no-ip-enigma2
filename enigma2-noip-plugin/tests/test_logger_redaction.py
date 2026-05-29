"""T011 — tests for noip.logger redaction (FR-021)."""
from __future__ import annotations

import logging
import os
import tempfile

import pytest

from noip import logger as logger_mod


@pytest.fixture(autouse=True)
def isolated_logger(monkeypatch: pytest.MonkeyPatch) -> None:
    """Redirect the log file to a temp path per test."""
    tmp = tempfile.NamedTemporaryFile(suffix=".log", delete=False)
    tmp.close()
    monkeypatch.setattr(logger_mod, "LOG_PATH", tmp.name)
    # Reset module-level singleton
    monkeypatch.setattr(logger_mod, "_LOGGER", None)
    yield
    try:
        os.unlink(tmp.name)
    except OSError:
        pass


def _read_log(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def test_password_value_redacted_in_message() -> None:
    log = logger_mod.get_logger()
    logger_mod.set_redaction_password("hunter2")
    log.info("Calling provider with password hunter2")
    contents = _read_log(logger_mod.LOG_PATH)
    assert "hunter2" not in contents
    assert "***" in contents


def test_authorization_header_value_redacted() -> None:
    log = logger_mod.get_logger()
    logger_mod.set_redaction_password("anything")
    log.info("Headers: Authorization: Basic ZXhhbXBsZTpQQVNTV09SRA==")
    contents = _read_log(logger_mod.LOG_PATH)
    assert "ZXhhbXBsZTpQQVNTV09SRA==" not in contents
    assert "Basic ***" in contents


def test_non_secret_lines_pass_through() -> None:
    log = logger_mod.get_logger()
    logger_mod.set_redaction_password("hunter2")
    log.info("Update successful for myhome.ddns.net")
    contents = _read_log(logger_mod.LOG_PATH)
    assert "Update successful" in contents
    assert "myhome.ddns.net" in contents


def test_debug_mode_toggle() -> None:
    log = logger_mod.get_logger()
    logger_mod.set_debug(False)
    log.debug("debug-line-A")
    contents_a = _read_log(logger_mod.LOG_PATH)
    assert "debug-line-A" not in contents_a

    logger_mod.set_debug(True)
    log.debug("debug-line-B")
    contents_b = _read_log(logger_mod.LOG_PATH)
    assert "debug-line-B" in contents_b


def test_empty_password_does_not_break() -> None:
    log = logger_mod.get_logger()
    logger_mod.set_redaction_password("")
    log.info("no password set, just info")
    contents = _read_log(logger_mod.LOG_PATH)
    assert "no password set" in contents

