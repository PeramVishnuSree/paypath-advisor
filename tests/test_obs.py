"""Observability tests (roadmap M5): metrics + PII-safe logging. No model."""
import json
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.infra import obs  # noqa: E402
from src.infra.obs import Metrics  # noqa: E402
from src.llm.base import AgentResult  # noqa: E402


def test_metrics_counters_and_latency_percentiles():
    m = Metrics()
    for ms in (10, 20, 30, 40, 100):
        m.observe_latency(ms)
    m.incr("ask.total", 3)
    snap = m.snapshot()
    assert snap["counters"]["ask.total"] == 3
    assert snap["latency_ms"]["count"] == 5
    assert snap["latency_ms"]["p50"] is not None
    assert snap["latency_ms"]["p95"] >= snap["latency_ms"]["p50"]


def test_record_ask_counts_tools_and_errors():
    m = Metrics()
    obs.record_ask("local-grounded", "cost of SJSU?",
                   AgentResult(answer="$28,920", tools_called=["lookup_college"]),
                   123.4, metrics=m)
    obs.record_ask("local-grounded", "bad",
                   AgentResult(answer="", error="boom"), 5.0, metrics=m)
    c = m.snapshot()["counters"]
    assert c["ask.total"] == 2
    assert c["tool.lookup_college"] == 1
    assert c["ask.error"] == 1


def test_log_event_redacts_pii(caplog):
    with caplog.at_level(logging.INFO, logger="paypath"):
        obs.log_event("ask", query="my ssn is 123-45-6789", config="local-grounded")
    logged = "".join(r.getMessage() for r in caplog.records)
    assert "123-45-6789" not in logged
    assert "REDACTED-SSN" in logged
    # confirm it's valid JSON with the event name
    rec = json.loads(caplog.records[-1].getMessage())
    assert rec["event"] == "ask"


if __name__ == "__main__":
    # Minimal standalone runner (caplog test needs pytest; skip it here).
    m = Metrics()
    obs.record_ask("x", "q", AgentResult(answer="a", tools_called=["t"]), 1.0, metrics=m)
    assert m.snapshot()["counters"]["ask.total"] == 1
    # PII redaction without pytest fixtures:
    assert "123-45-6789" not in obs._scrub("ssn 123-45-6789")
    print("PASS  standalone obs checks")
