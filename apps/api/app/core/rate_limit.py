"""Rate limit simples por janela deslizante, em memória.

Suficiente para um único processo da API (o caso atual). Se escalarmos para
vários workers/réplicas, troque por uma implementação em Redis com a mesma
interface (ver docs/decisions.md, ADR-006).
"""

import time
from collections import deque


class SlidingWindowLimiter:
    def __init__(self, max_hits: int, window_seconds: int) -> None:
        self.max_hits = max_hits
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = {}

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self._hits.setdefault(key, deque())
        while bucket and bucket[0] <= now - self.window:
            bucket.popleft()
        return bucket

    def is_blocked(self, key: str) -> bool:
        return len(self._prune(key, time.monotonic())) >= self.max_hits

    def retry_after(self, key: str) -> int:
        bucket = self._prune(key, time.monotonic())
        if not bucket:
            return 0
        return max(1, int(bucket[0] + self.window - time.monotonic()))

    def hit(self, key: str) -> None:
        self._prune(key, time.monotonic()).append(time.monotonic())

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)
