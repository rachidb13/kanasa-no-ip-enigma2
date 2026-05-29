"""T014 — bounded ring buffer for UpdateRecord history.

Constitution §III: bounded memory. Default maxlen = 50 (data-model.md).
"""
from __future__ import annotations

from collections import deque
from typing import Generic, Iterator, TypeVar

__all__ = ["RingBuffer"]

T = TypeVar("T")


class RingBuffer(Generic[T]):
    """Fixed-capacity FIFO buffer; oldest item evicted on push when full.

    Iteration order is newest-first to match UI display conventions.
    """

    def __init__(self, maxlen: int = 50) -> None:
        if maxlen < 1:
            raise ValueError("maxlen must be >= 1")
        self._buf: deque[T] = deque(maxlen=maxlen)

    def push(self, item: T) -> None:
        self._buf.append(item)

    def latest(self) -> T | None:
        return self._buf[-1] if self._buf else None

    def clear(self) -> None:
        self._buf.clear()

    def __iter__(self) -> Iterator[T]:
        # newest first
        return reversed(self._buf)

    def __len__(self) -> int:
        return len(self._buf)

