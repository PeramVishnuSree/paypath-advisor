"""Per-client token-bucket rate limiting (roadmap M4.3).

A public demo endpoint must resist cost-abuse: an unbounded client could run up LLM
compute. This is a safety control as much as a cost one. In-process and
dependency-free; move the bucket state to Redis when the service goes multi-process."""
from __future__ import annotations

import threading
import time


class TokenBucket:
    def __init__(self, capacity: float = 20, refill_per_sec: float = 0.5):
        self.capacity = capacity
        self.refill_per_sec = refill_per_sec
        self._tokens = float(capacity)
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def allow(self, cost: float = 1.0) -> bool:
        with self._lock:
            now = time.monotonic()
            self._tokens = min(
                self.capacity, self._tokens + (now - self._last) * self.refill_per_sec
            )
            self._last = now
            if self._tokens >= cost:
                self._tokens -= cost
                return True
            return False


class RateLimiter:
    """Keeps one bucket per client key (e.g. IP)."""

    def __init__(self, capacity: float = 20, refill_per_sec: float = 0.5):
        self.capacity = capacity
        self.refill_per_sec = refill_per_sec
        self._buckets: dict[str, TokenBucket] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, cost: float = 1.0) -> bool:
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = TokenBucket(self.capacity, self.refill_per_sec)
                self._buckets[key] = bucket
        return bucket.allow(cost)
