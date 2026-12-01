"""Deterministic loan-repayment calculator.

This is pure arithmetic with a known-correct result, which makes it (a) a
meaningful tool — LLMs are unreliable at this math — and (b) exact ground truth
for evaluating calculation queries.

Standard fixed-rate amortization:
    M = P * r / (1 - (1 + r)^(-n))
where r is the monthly rate and n is the number of monthly payments.
"""
from __future__ import annotations


def calculate_loan(
    principal: float,
    annual_rate_pct: float,
    years: float,
) -> dict:
    """Compute monthly payment, total paid, and total interest for a fixed-rate loan.

    Args:
        principal: loan amount in dollars (> 0).
        annual_rate_pct: annual interest rate as a percentage, e.g. 6.5 for 6.5%.
        years: repayment term in years (> 0). 10 = the federal Standard plan.

    Returns:
        dict with monthly_payment, total_paid, total_interest, and the echoed inputs,
        all dollar values rounded to cents.
    """
    # LLMs often pass numbers as strings (e.g. "27000"); coerce before math.
    principal = float(principal)
    annual_rate_pct = float(annual_rate_pct)
    years = float(years)

    if principal <= 0:
        raise ValueError("principal must be greater than 0")
    if years <= 0:
        raise ValueError("years must be greater than 0")
    if annual_rate_pct < 0:
        raise ValueError("annual_rate_pct cannot be negative")

    n = int(round(years * 12))
    monthly_rate = (annual_rate_pct / 100.0) / 12.0

    if monthly_rate == 0:  # 0% loan: straight-line repayment
        monthly_payment = principal / n
    else:
        monthly_payment = (
            principal * monthly_rate / (1 - (1 + monthly_rate) ** (-n))
        )

    total_paid = monthly_payment * n
    total_interest = total_paid - principal

    return {
        "monthly_payment": round(monthly_payment, 2),
        "total_paid": round(total_paid, 2),
        "total_interest": round(total_interest, 2),
        "num_payments": n,
        "inputs": {
            "principal": principal,
            "annual_rate_pct": annual_rate_pct,
            "years": years,
        },
    }


# JSON schema describing this tool to an LLM (provider-neutral).
CALCULATOR_TOOL_SCHEMA = {
    "name": "calculate_loan",
    "description": (
        "Calculate the exact monthly payment, total amount paid, and total interest "
        "for a fixed-rate student loan using standard amortization. Use this for ANY "
        "question involving loan math — never compute payments or interest yourself."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "principal": {
                "type": "number",
                "description": "Loan amount in dollars, e.g. 27000",
            },
            "annual_rate_pct": {
                "type": "number",
                "description": "Annual interest rate as a percent, e.g. 6.5",
            },
            "years": {
                "type": "number",
                "description": "Repayment term in years, e.g. 10 for the Standard plan",
            },
        },
        "required": ["principal", "annual_rate_pct", "years"],
    },
}


if __name__ == "__main__":
    # Quick sanity check: $27,000 at 6.5% over 10 years.
    import json

    print(json.dumps(calculate_loan(27000, 6.5, 10), indent=2))
