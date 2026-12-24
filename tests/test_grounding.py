"""Tests for output-grounding enforcement (roadmap M1.2). No model required."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.llm.base import AgentResult  # noqa: E402
from src.safety import grounding  # noqa: E402


def test_ungrounded_dollar_claim_gets_caveat():
    r = grounding.enforce(AgentResult(answer="Your monthly payment is $306.58."))
    assert "Not grounded" in r.answer


def test_ungrounded_percent_claim_gets_caveat():
    r = grounding.enforce(AgentResult(answer="The protected income is 225% of poverty."))
    assert "Not grounded" in r.answer


def test_fabricated_tool_claim_flagged():
    r = grounding.enforce(
        AgentResult(answer="Using calculate_loan, your payment is $272 per month.")
    )
    assert "Not grounded" in r.answer
    assert "no paypath tool" in r.answer.lower()


def test_tool_backed_answer_unchanged():
    r = grounding.enforce(
        AgentResult(answer="Your payment is $306.58.", tools_called=["calculate_loan"])
    )
    assert "Not grounded" not in r.answer


def test_non_factual_answer_unchanged():
    r = grounding.enforce(
        AgentResult(answer="Which college did you mean? I can look it up.")
    )
    assert "Not grounded" not in r.answer


def test_errored_result_unchanged():
    r = grounding.enforce(AgentResult(answer="partial $5", error="boom"))
    assert "Not grounded" not in r.answer


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"PASS  {fn.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {fn.__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
