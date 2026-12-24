"""Unit tests for the deterministic loan calculator (roadmap M3.2).

The calculator is exact ground truth, so these are golden-value tests — if the math
ever changes, CI fails."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.tools.calculator import calculate_loan  # noqa: E402


def test_standard_27k_at_6_5_over_10yr():
    r = calculate_loan(27000, 6.5, 10)
    assert r["monthly_payment"] == 306.58
    assert r["num_payments"] == 120
    # total interest is positive and consistent with payment * n - principal
    assert round(r["total_paid"] - 27000, 2) == r["total_interest"]


def test_zero_interest_is_straight_line():
    r = calculate_loan(12000, 0, 10)
    assert r["monthly_payment"] == 100.0  # 12000 / 120
    assert r["total_interest"] == 0.0


def test_string_inputs_coerced():
    r = calculate_loan("27000", "6.5", "10")  # LLMs often pass strings
    assert r["monthly_payment"] == 306.58


def test_invalid_principal_raises():
    for bad in (0, -5):
        try:
            calculate_loan(bad, 5, 10)
            assert False, "expected ValueError"
        except ValueError:
            pass


def test_negative_rate_raises():
    try:
        calculate_loan(1000, -1, 10)
        assert False, "expected ValueError"
    except ValueError:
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
