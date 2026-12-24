"""Tiny thread-safe TTL cache (roadmap M4.3).

Used to memoize idempotent external lookups (College Scorecard) so repeated
questions about the same college don't re-hit the API. Deliberately dependency-free
and in-process; swap for Redis when the service becomes multi-process (M4.2)."""
from __future__ import annotations

import threading
import time


class TTLCache:
    def __init__(self, ttl_seconds: float = 3600, max_entries: int = 512):
        self.ttl = ttl_seconds
        self.max_entries = max_entries
        self._data: dict = {}
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            expires_at, value = item
            if time.monotonic() > expires_at:
                self._data.pop(key, None)
                return None
            return value

    def set(self, key, value):
        with self._lock:
            if key not in self._data and len(self._data) >= self.max_entries:
                # Simple eviction: drop the oldest-inserted entry.
                self._data.pop(next(iter(self._data)))
            self._data[key] = (time.monotonic() + self.ttl, value)

    def clear(self):
        with self._lock:
            self._data.clear()
