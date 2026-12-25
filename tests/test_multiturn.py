"""Multi-turn memory + clickable citations (roadmap M8). No model required.

The two UI-helper tests import ``src.app`` (which imports gradio); they skip cleanly
if gradio isn't installed, so the suite passes in a minimal env. CI installs gradio."""
import importlib.util
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agent import PayPathAgent  # noqa: E402
from src.config import CONFIGS  # noqa: E402
from src.llm.base import AgentResult, LLMAdapter  # noqa: E402

_HAS_GRADIO = importlib.util.find_spec("gradio") is not None
_needs_ui = pytest.mark.skipif(not _HAS_GRADIO, reason="gradio not installed (UI test)")


class RecordingAdapter(LLMAdapter):
    def __init__(self):
        self.seen_history = "unset"

    def run(self, system_prompt, user_query, history=None):
        self.seen_history = history
        return AgentResult(answer="ok", tools_called=["search_policy_docs"])


def test_agent_forwards_history_to_adapter():
    a = PayPathAgent(CONFIGS["local-grounded"])
    a.adapter = RecordingAdapter()
    hist = [{"role": "user", "content": "cost of SJSU?"},
            {"role": "assistant", "content": "$28,920"}]
    a.ask("what about Berkeley?", history=hist)
    assert a.adapter.seen_history == hist


@_needs_ui
def test_history_helper_appends_and_caps():
    from src.app import _append_history, MAX_HISTORY_TURNS

    hist = []
    for i in range(MAX_HISTORY_TURNS + 3):
        hist = _append_history(hist, f"q{i}", f"a{i}")
    assert len(hist) == 2 * MAX_HISTORY_TURNS            # capped
    assert hist[-1] == {"role": "assistant", "content": f"a{MAX_HISTORY_TURNS + 2}"}
    assert hist[-2] == {"role": "user", "content": f"q{MAX_HISTORY_TURNS + 2}"}


@_needs_ui
def test_clickable_citation_links_to_source_url():
    from src.app import format_evidence

    trace = [{
        "tool": "search_policy_docs",
        "input": {"query": "pslf"},
        "result": "[Passage 1] (source: pslf_public_service_forgiveness_2026-12.txt) "
                  "PSLF forgives after 120 payments.",
    }]
    ev = format_evidence(trace)
    assert "https://studentaid.gov" in ev   # citation is a markdown link
    assert "snapshot 2026-12-01" in ev


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    failed = skipped = 0
    for fn in tests:
        try:
            fn(); print(f"PASS  {fn.__name__}")
        except ModuleNotFoundError as exc:  # optional UI dep absent
            skipped += 1; print(f"SKIP  {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1; print(f"FAIL  {fn.__name__}: {exc}")
    print(f"\n{len(tests) - failed - skipped}/{len(tests)} passed, {skipped} skipped")
    sys.exit(1 if failed else 0)
