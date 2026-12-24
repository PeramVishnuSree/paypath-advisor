"""Output-grounding enforcement — Milestone 1.2 of the production roadmap.

Our evaluation showed two failure modes when the model answers without evidence:
(1) it states a specific figure that no tool produced, and (2) it *claims* to have
used a tool ("I used calculate_loan...") when none actually fired. Both present
fabrication as fact.

This is a deterministic post-generation check. It does not re-run the model; it looks
at the finished answer together with which tools actually fired, and appends a visible
"not grounded" caveat when a factual claim is not backed by a tool call. An answer that
a tool did back, and an answer that makes no factual claim (a clarifying question or a
refusal), are left unchanged.

Prompt instructions alone are necessary but not sufficient — the model can ignore them,
which is exactly what the eval caught. This check is the structural backstop.
"""
from __future__ import annotations

import re

from src.llm.base import AgentResult

# A concrete figure: a dollar amount, a percentage, or "N payments / N years / months".
_FACTUAL_CLAIM = re.compile(
    r"\$\s?\d"                       # $20,000
    r"|\b\d+(?:\.\d+)?\s?%"          # 6.5%
    r"|\b\d[\d,]*\s?(?:payments?|years?|months?)\b",  # 120 payments, 20 years
    re.IGNORECASE,
)

# The model claiming it used a tool / data source.
_TOOL_CLAIM = re.compile(
    r"\b(?:calculate_loan|lookup_college|search_policy_docs)\b"
    r"|\bthe (?:tool|calculator|scorecard)\b"
    r"|\b(?:using|used|called|ran|per|according to) (?:the )?(?:tool|calculator|scorecard|loan calculator)\b"
    r"|\bi (?:used|called|ran|computed with|looked up)\b",
    re.IGNORECASE,
)

_UNGROUNDED_CAVEAT = (
    "\n\n> \u26a0\ufe0f **Not grounded:** this answer was produced without consulting "
    "PayPath's data sources (college data, the loan calculator, or the policy "
    "documents), so treat any figures or policy details as unverified."
)
_FABRICATED_TOOL_CAVEAT = (
    "\n\n> \u26a0\ufe0f **Not grounded:** no PayPath tool or data source was actually "
    "used to produce this answer, despite any statement above that one was. Treat any "
    "figures or policy details as unverified."
)


def enforce(result: AgentResult) -> AgentResult:
    """Append a grounding caveat when a factual answer isn't backed by a tool call.

    Mutates and returns ``result``. No-op when a tool fired, when there's no factual
    claim, or when the run errored (the error is surfaced separately).
    """
    if result.error or result.tools_called:
        return result

    answer = result.answer or ""
    claims_tool_use = bool(_TOOL_CLAIM.search(answer))
    has_factual_claim = bool(_FACTUAL_CLAIM.search(answer))

    if claims_tool_use:
        result.answer = answer + _FABRICATED_TOOL_CAVEAT
        result.trace.append({"step": "grounding", "flag": "fabricated_tool_claim"})
    elif has_factual_claim:
        result.answer = answer + _UNGROUNDED_CAVEAT
        result.trace.append({"step": "grounding", "flag": "ungrounded_claim"})
    return result
