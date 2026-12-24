"""Unit tests for the tool registry (roadmap M3.2). No model required."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.tools.registry import build_registry  # noqa: E402


def test_default_registry_exposes_all_three_tools():
    names = build_registry(use_retrieval=True).names
    assert set(names) == {"calculate_loan", "lookup_college", "search_policy_docs"}


def test_no_retrieval_withholds_policy_tool():
    names = build_registry(use_retrieval=False).names
    assert "search_policy_docs" not in names
    assert "calculate_loan" in names and "lookup_college" in names


def test_execute_calculate_loan_returns_json():
    out = build_registry().execute("calculate_loan",
                                   {"principal": 27000, "annual_rate_pct": 6.5, "years": 10})
    data = json.loads(out)
    assert data["monthly_payment"] == 306.58


def test_unknown_tool_returns_error_json_not_raise():
    out = build_registry().execute("nope", {})
    assert json.loads(out)["error"].startswith("unknown tool")


def test_tool_exception_surfaced_as_json():
    # principal 0 raises ValueError inside the tool; registry must return it as data.
    out = build_registry().execute("calculate_loan",
                                   {"principal": 0, "annual_rate_pct": 5, "years": 10})
    assert "error" in json.loads(out)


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
