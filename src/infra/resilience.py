"""Retry-with-backoff and a circuit breaker for external calls (roadmap M4.3).

A hung or flaky upstream (Scorecard, a hosted model) should never crash the service
or let it hammer a failing dependency. ``retry_call`` handles transient failures;
``CircuitBreaker`` stops calling an upstream that is consistently failing and recovers
automatically after a cool-down. Per-request timeouts stay the caller's job (e.g.
``requests.get(..., timeout=...)``), which this composes with."""
from __future__ import annotations

import time
from typing import Callable, TypeVar

T = TypeVar("T")


class CircuitOpenError(RuntimeError):
    """Raised when the breaker is open and a call is short-circuited."""


def retry_call(fn: Callable[[], T], *, retries: int = 2, backoff: float = 0.5,
               exceptions: tuple[type[BaseException], ...] = (Exception,)) -> T:
    """Call ``fn`` up to ``retries + 1`` times with exponential backoff."""
    last: BaseException | None = None
    for attempt in range(retries + 1):
        try:
            return fn()
        except exceptions as exc:
            last = exc
            if attempt < retries:
                time.sleep(backoff * (2 ** attempt))
    assert last is not None
    raise last


class CircuitBreaker:
    def __init__(self, fail_max: int = 5, reset_after: float = 30.0):
        self.fail_max = fail_max
        self.reset_after = reset_after
        self._fails = 0
        self._opened_at: float | None = None

    @property
    def is_open(self) -> bool:
        if self._opened_at is None:
            return False
        # After the cool-down, allow a trial call (half-open).
        return (time.monotonic() - self._opened_at) < self.reset_after

    def record_success(self) -> None:
        self._fails = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._fails += 1
        if self._fails >= self.fail_max:
            self._opened_at = time.monotonic()

    def call(self, fn: Callable[[], T]) -> T:
        if self.is_open:
            raise CircuitOpenError("circuit open")
        try:
            result = fn()
        except Exception:
            self.record_failure()
            raise
        self.record_success()
        return result
