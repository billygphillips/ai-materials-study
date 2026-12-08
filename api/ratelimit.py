"""A small in-memory sliding-window rate limiter.

It remembers, per key, when each recent request happened and refuses a new one if the key
already made `limit` requests in the last `window` seconds. The memory is per process: with
several API instances each has its own count, and a restart forgets everything. That is
fine for the one instance we run; a shared limiter (for example in the database) would be
needed to scale out.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    def __init__(self, window_seconds: float = 3600.0) -> None:
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()  # route handlers run in several threads

    def allow(self, key: str, limit: int, now: float | None = None) -> bool:
        """Record a request for `key` and return True, or return False (nothing recorded)."""
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            if len(self._hits) > 10_000:  # keep memory bounded
                self._forget_idle(now)
            return True

    def refund(self, key: str) -> None:
        """Take back the most recent request recorded for `key`: used when a request that was
        counted is then refused for a reason that is not the caller's doing (server busy)."""
        with self._lock:
            hits = self._hits.get(key)
            if hits:
                hits.pop()

    def _forget_idle(self, now: float) -> None:
        for key in [k for k, h in self._hits.items() if not h or h[-1] <= now - self.window]:
            del self._hits[key]
