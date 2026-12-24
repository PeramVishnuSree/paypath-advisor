"""Agent-wrapper tests with a fake adapter (roadmap M3.2) — no model/Ollama.

Verifies the safety wiring in PayPathAgent.ask: PII block, and grounding enforcement
applied for grounded configs but not for the no-grounding comparison config."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agent import PayPathAgent  # noqa: E402
from src.config import CONFIGS  # noqa: E402
from src.llm.base import AgentResult, LLMAdapter  # noqa: E402


class FakeAdapter(LLMAdapter):
    def __init__(self, answer, tools=None):
        self.answer, self.tools = answer, tools or []
        self.seen_query = None

    def run(self, system_prompt, user_query, history=None):
        self.seen_query = user_query
        return AgentResult(answer=self.answer, tools_called=list(self.tools))


def _agent(config_key, answer, tools=None):
    a = PayPathAgent(CONFIGS[config_key])
    a.adapter = FakeAdapter(answer, tools)  # swap real adapter for a fake
    return a


def test_grounded_config_flags_untool_factual_answer():
    a = _agent("local-grounded", "The annual cost is $28,920.")
    r = a.ask("cost of SJSU?")
    assert "Not grounded" in r.answer


def test_grounded_config_leaves_tool_backed_answer_alone():
    a = _agent("local-grounded", "Your payment is $306.58.", tools=["calculate_loan"])
    r = a.ask("payment on 27k?")
    assert "Not grounded" not in r.answer


def test_nogrounding_config_does_not_add_caveat():
    a = _agent("local-nogrounding", "The annual cost is $28,920.")
    r = a.ask("cost of SJSU?")
    assert "Not grounded" not in r.answer  # comparison config left raw


def test_pii_blocked_before_adapter():
    a = _agent("local-grounded", "SHOULD NOT BE RETURNED")
    r = a.ask("my ssn is 123-45-6789")
    assert "123-45-6789" not in r.answer
    assert a.adapter.seen_query is None  # adapter never called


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
