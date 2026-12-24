"""Tests for resilience, caching, and rate limiting (roadmap M4). No network/model."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.infra.cache import TTLCache  # noqa: E402
from src.infra.ratelimit import RateLimiter, TokenBucket  # noqa: E402
from src.infra.resilience import CircuitBreaker, CircuitOpenError, retry_call  # noqa: E402


# ---- retry_call ----

def test_retry_succeeds_after_transient_failures():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ValueError("transient")
        return "ok"

    assert retry_call(flaky, retries=3, backoff=0, exceptions=(ValueError,)) == "ok"
    assert calls["n"] == 3


def test_retry_reraises_after_exhausting():
    def always_fail():
        raise ValueError("boom")

    try:
        retry_call(always_fail, retries=2, backoff=0, exceptions=(ValueError,))
        assert False, "expected ValueError"
    except ValueError:
        pass


# ---- CircuitBreaker ----

def test_circuit_opens_after_fail_max_then_short_circuits():
    cb = CircuitBreaker(fail_max=2, reset_after=60)

    def fail():
        raise RuntimeError("down")

    for _ in range(2):
        try:
            cb.call(fail)
        except RuntimeError:
            pass
    assert cb.is_open
    try:
        cb.call(lambda: "should not run")
        assert False, "expected CircuitOpenError"
    except CircuitOpenError:
        pass


def test_circuit_success_resets():
    cb = CircuitBreaker(fail_max=2, reset_after=60)
    try:
        cb.call(lambda: (_ for _ in ()).throw(RuntimeError()))
    except RuntimeError:
        pass
    assert cb.call(lambda: "ok") == "ok"
    assert not cb.is_open


# ---- TTLCache ----

def test_cache_hit_and_miss():
    c = TTLCache(ttl_seconds=60)
    assert c.get("k") is None
    c.set("k", 123)
    assert c.get("k") == 123


def test_cache_expiry():
    c = TTLCache(ttl_seconds=-1)  # already expired
    c.set("k", 1)
    assert c.get("k") is None


# ---- RateLimiter ----

def test_token_bucket_blocks_when_empty():
    b = TokenBucket(capacity=2, refill_per_sec=0)
    assert b.allow() and b.allow()
    assert not b.allow()  # exhausted, no refill


def test_rate_limiter_is_per_key():
    rl = RateLimiter(capacity=1, refill_per_sec=0)
    assert rl.allow("a")
    assert not rl.allow("a")   # a exhausted
    assert rl.allow("b")       # b independent


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in tests:
        try:
            fn(); print(f"PASS  {fn.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1; print(f"FAIL  {fn.__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
