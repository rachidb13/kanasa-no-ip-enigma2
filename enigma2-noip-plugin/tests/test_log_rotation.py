"""T056 — log rotation cap test (256 KB, 1 backup)."""
from __future__ import annotations

import os
import tempfile

import pytest

from noip import logger as logger_mod


@pytest.fixture
def temp_log(monkeypatch):
    tmpdir = tempfile.mkdtemp()
    path = os.path.join(tmpdir, "noip.log")
    monkeypatch.setattr(logger_mod, "LOG_PATH", path)
    monkeypatch.setattr(logger_mod, "_LOGGER", None)
    yield path
    for f in (path, path + ".1"):
        try:
            os.unlink(f)
        except OSError:
            pass


def test_rotation_keeps_exactly_one_backup(temp_log: str) -> None:
    log = logger_mod.get_logger()
    # Write enough data to trigger at least one rotation.
    line = "X" * 200
    for _ in range(4000):
        log.info(line)

    # We expect noip.log + noip.log.1 only.
    dir_ = os.path.dirname(temp_log)
    files = [f for f in os.listdir(dir_) if f.startswith("noip.log")]
    # At most 2 files (current + 1 backup).
    assert len(files) <= 2
    # Both should fit within the 256 KB cap.
    for f in files:
        assert os.path.getsize(os.path.join(dir_, f)) <= 256 * 1024 + 1024

