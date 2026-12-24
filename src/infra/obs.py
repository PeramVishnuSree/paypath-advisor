"""PII-safe observability (roadmap M5).

We cannot operate or improve what we cannot see — but a financial-info tool must
never log a user's personal data. So every log line routes its free-text fields
through the same PII scrubber used by the guardrail (redacted copy only), and we keep
lightweight in-process metrics (request counts, tool usage, error/abstention rate,
latency p50/p95). Swap the in-process metrics for a real backend (Prometheus/OTEL)
when the service goes multi-process (roadmap M4.2/M7)."""
from __future__ import annotations

import json
import logging
import threading

from src.safety import pii

_logger = logging.getLogger("paypath")

# Fields that may contain user free text and must be redacted before logging.
_SENSITIVE_FIELDS = ("query", "answer")


def _scrub(value):
    if isinstance(value, str):
        return pii.scan(value).redacted
    return value


class Metrics:
    def __init__(self, keep_latencies: int = 1000):
        self._lock = threading.Lock()
        self._keep = keep_latencies
        self.counters: dict[str, int] = {}
        self.latencies_ms: list[float] = []

    def incr(self, name: str, by: int = 1) -> None:
        with self._lock:
            self.counters[name] = self.counters.get(name, 0) + by

    def observe_latency(self, ms: float) -> None:
        with self._lock:
            self.latencies_ms.append(ms)
            if len(self.latencies_ms) > self._keep:
                self.latencies_ms = self.latencies_ms[-self._keep:]

    def snapshot(self) -> dict:
        with self._lock:
            lat = sorted(self.latencies_ms)

            def pct(p: int):
                if not lat:
                    return None
                idx = min(len(lat) - 1, int(p / 100 * len(lat)))
                return round(lat[idx], 1)

            return {
                "counters": dict(self.counters),
                "latency_ms": {"count": len(lat), "p50": pct(50), "p95": pct(95)},
            }


METRICS = Metrics()


def log_event(event: str, **fields) -> None:
    """Emit one structured JSON log line, redacting sensitive free-text fields."""
    safe = {k: (_scrub(v) if k in _SENSITIVE_FIELDS else v) for k, v in fields.items()}
    _logger.info(json.dumps({"event": event, **safe}, default=str))


def record_ask(config_key: str, query: str, result, latency_ms: float,
               metrics: Metrics = METRICS) -> None:
    """Record one answered query: counters, latency, and a scrubbed log line."""
    metrics.incr("ask.total")
    if getattr(result, "error", None):
        metrics.incr("ask.error")
    for tool in getattr(result, "tools_called", []) or []:
        metrics.incr(f"tool.{tool}")
    if not getattr(result, "tools_called", None) and not getattr(result, "error", None):
        # No tool fired: either an abstention/refusal or an ungrounded answer.
        metrics.incr("ask.no_tool")
    metrics.observe_latency(latency_ms)
    log_event(
        "ask",
        config=config_key,
        query=query,
        tools=getattr(result, "tools_called", []),
        error=getattr(result, "error", None),
        latency_ms=round(latency_ms, 1),
    )
