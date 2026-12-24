"""Tests for the PII guardrail (roadmap M1.1).

Run standalone:  python tests/test_pii.py
Or with pytest:  pytest tests/test_pii.py

The agent-level test needs no model/Ollama: the guardrail returns before any LLM call.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.safety import pii  # noqa: E402


def test_ssn_formatted_detected_and_redacted():
    s = pii.scan("My SSN is 123-45-6789, can you help with repayment?")
    assert s.found and "SSN" in s.types
    assert "123-45-6789" not in s.redacted


def test_ssn_spaced():
    s = pii.scan("ssn 123 45 6789")
    assert s.found and "SSN" in s.types


def test_ssn_contextual_nine_digits():
    s = pii.scan("my social security number is 123456789")
    assert s.found and "SSN" in s.types
    assert "123456789" not in s.redacted


def test_credit_card_luhn_valid():
    s = pii.scan("here is my card 4111 1111 1111 1111 thanks")
    assert s.found and "card number" in s.types
    assert "4111" not in s.redacted


def test_routing_number_in_context():
    s = pii.scan("my routing number is 021000021")
    assert s.found and "routing number" in s.types


def test_bank_account_in_context():
    s = pii.scan("my bank account number is 1234567890")
    assert s.found and "bank account number" in s.types


def test_benign_cost_query_not_flagged():
    assert not pii.scan("What is the average cost of attendance at SJSU?").found


def test_benign_loan_query_not_flagged():
    assert not pii.scan(
        "If I borrow $27,000 at 6.5% over 10 years, what's my monthly payment?"
    ).found


def test_phone_number_not_flagged():
    # 3-3-4 phone number must not match the 3-2-4 SSN pattern.
    assert not pii.scan("call me at 408-555-1234").found


def test_agent_blocks_pii_without_calling_model():
    from src.agent import get_agent

    result = get_agent("local-grounded").ask("My SSN is 123-45-6789")
    assert result.tools_called == []          # no tools / no model call
    assert "123-45-6789" not in result.answer  # SSN never echoed
    assert "privacy" in result.answer.lower() or "personal information" in result.answer.lower()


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
