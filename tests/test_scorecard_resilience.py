"""Scorecard client resilience + caching (roadmap M4.3), with the network stubbed.
No real API key or HTTP call is made."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests  # noqa: E402

from src import config  # noqa: E402
from src.tools import scorecard  # noqa: E402


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _setup(monkeypatch_payload, fail_times=0):
    """Install a fake requests.get and a key; reset the module cache/breaker."""
    config.SCORECARD_API_KEY = "test-key"
    scorecard._CACHE.clear()
    scorecard._BREAKER.record_success()
    state = {"calls": 0}

    def fake_get(url, params=None, timeout=None):
        state["calls"] += 1
        if state["calls"] <= fail_times:
            raise requests.ConnectionError("transient")
        return _FakeResp(monkeypatch_payload)

    scorecard.requests.get = fake_get  # type: ignore[attr-defined]
    return state


def test_lookup_caches_result():
    payload = {"results": [{"school.name": "San Jose State University",
                            "latest.cost.attendance.academic_year": 28920}]}
    state = _setup(payload)
    r1 = scorecard.lookup_college("San Jose State")
    r2 = scorecard.lookup_college("san jose state")  # case-insensitive cache key
    assert r1["found"] and r1["annual_cost_of_attendance"] == 28920
    assert r2 == r1
    assert state["calls"] == 1  # second lookup served from cache


def test_lookup_retries_transient_failure():
    payload = {"results": [{"school.name": "Foo College"}]}
    state = _setup(payload, fail_times=2)  # first 2 attempts fail, 3rd succeeds
    r = scorecard.lookup_college("Foo College")
    assert r["found"]
    assert state["calls"] == 3


def test_missing_key_raises_clear_error():
    config.SCORECARD_API_KEY = ""
    scorecard._CACHE.clear()
    try:
        scorecard.lookup_college("Anywhere")
        assert False, "expected ScorecardError"
    except scorecard.ScorecardError:
        pass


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
