"""T010 — tests for noip.ring_buffer."""
from __future__ import annotations

from noip.ring_buffer import RingBuffer


def test_push_under_capacity() -> None:
    rb: RingBuffer[int] = RingBuffer(maxlen=5)
    for i in range(3):
        rb.push(i)
    assert len(rb) == 3
    assert list(rb) == [2, 1, 0]  # newest first


def test_evicts_oldest_when_full() -> None:
    rb: RingBuffer[int] = RingBuffer(maxlen=50)
    for i in range(60):
        rb.push(i)
    assert len(rb) == 50
    # Newest first → first element is 59, last is 10
    items = list(rb)
    assert items[0] == 59
    assert items[-1] == 10
    assert 9 not in items


def test_latest() -> None:
    rb: RingBuffer[int] = RingBuffer(maxlen=5)
    assert rb.latest() is None
    rb.push(1)
    rb.push(2)
    assert rb.latest() == 2


def test_iteration_order_newest_first() -> None:
    rb: RingBuffer[str] = RingBuffer(maxlen=3)
    for c in "abc":
        rb.push(c)
    assert list(rb) == ["c", "b", "a"]


def test_clear_releases_items() -> None:
    rb: RingBuffer[int] = RingBuffer(maxlen=10)
    for i in range(5):
        rb.push(i)
    assert len(rb) == 5
    rb.clear()
    assert len(rb) == 0
    assert rb.latest() is None
    assert list(rb) == []


def test_default_maxlen_50() -> None:
    rb: RingBuffer[int] = RingBuffer()  # default maxlen = 50
    for i in range(100):
        rb.push(i)
    assert len(rb) == 50

