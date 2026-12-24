"""Corpus freshness + retriever backend selection (roadmap M6). No model."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import config  # noqa: E402
from src.tools import retriever  # noqa: E402


def test_freshness_fresh_relative_to_snapshot():
    # Snapshots are 2026-12-01; "today" a month later is within 180 days → not stale.
    r = retriever.corpus_freshness(max_age_days=180,
                                   today=datetime.date(2027, 1, 1))
    assert r["stale"] == []
    assert r["newest"] == "2026-12-01"


def test_freshness_flags_stale_when_old():
    # A year later, 180-day threshold → everything stale.
    r = retriever.corpus_freshness(max_age_days=180,
                                   today=datetime.date(2027, 12, 1))
    assert len(r["stale"]) > 0


def test_default_backend_is_tfidf():
    assert type(retriever._build_default_retriever()).__name__ == "PolicyRetriever"


def test_embedding_backend_falls_back_when_unavailable(monkeypatch=None):
    old = config.RETRIEVER_BACKEND
    config.RETRIEVER_BACKEND = "embedding"
    try:
        # sentence-transformers isn't installed in CI → must fall back, not crash.
        r = retriever._build_default_retriever()
        assert type(r).__name__ in ("PolicyRetriever", "EmbeddingRetriever")
    finally:
        config.RETRIEVER_BACKEND = old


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
