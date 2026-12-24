"""PII guardrail — Milestone 1.1 of the production roadmap.

PayPath never needs a user's Social Security number, card number, or bank details to
answer a question about college cost, aid, or loan repayment. So if the input looks
like it contains that kind of sensitive identifier, we refuse to process the message:
it is never sent to the model and never logged. The user is asked to re-send without it.

Scope (deliberate): high-confidence financial / government identifiers only —
Social Security numbers, payment-card numbers (Luhn-validated), and bank routing /
account numbers given in context. We intentionally do NOT treat emails or phone numbers
as blocking PII; they are common and low-risk here, and flagging them would reject
legitimate questions. This is a deterministic first layer; an optional model-based
classifier can be added later if patterns prove insufficient.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Formatted SSN: 3-2-4 with dash or space separators (won't match a 3-3-4 phone number).
_SSN_FORMATTED = re.compile(r"\b\d{3}[-\s]\d{2}[-\s]\d{4}\b")
# A bare 9-digit number only when it appears next to "SSN"/"social security".
_SSN_CONTEXT = re.compile(
    r"(?i)\b(?:ssn|social security(?:\s+number)?)\b[^\d]{0,15}(\d{9})\b"
)
# 13–19 digits (payment cards), allowing single space/dash separators, not inside a
# longer digit run. Validated with Luhn before we treat it as a card.
_CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
# Bank routing / account numbers, only when named.
_ROUTING_CONTEXT = re.compile(r"(?i)\brouting(?:\s+number)?\b[^\d]{0,15}(\d{9})\b")
_ACCOUNT_CONTEXT = re.compile(
    r"(?i)\b(?:bank\s+)?account(?:\s+number)?\b[^\d]{0,15}(\d{6,17})\b"
)


def _luhn_ok(digits: str) -> bool:
    """Luhn checksum — cuts false positives on arbitrary long digit strings."""
    total, parity = 0, len(digits) % 2
    for i, ch in enumerate(digits):
        d = int(ch)
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


@dataclass
class PIIScan:
    found: bool
    types: list[str] = field(default_factory=list)
    redacted: str = ""


def scan(text: str) -> PIIScan:
    """Return whether the text contains high-confidence PII, which kinds, and a
    redacted copy safe to log."""
    if not text:
        return PIIScan(False, [], text or "")

    types: set[str] = set()
    redacted = text

    def _redact_ssn(_m: re.Match) -> str:
        types.add("SSN")
        return "[REDACTED-SSN]"

    redacted = _SSN_FORMATTED.sub(_redact_ssn, redacted)
    for m in _SSN_CONTEXT.finditer(redacted):
        types.add("SSN")
        redacted = redacted.replace(m.group(1), "[REDACTED-SSN]")

    def _maybe_card(m: re.Match) -> str:
        raw = m.group(0)
        digits = re.sub(r"\D", "", raw)
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            types.add("card number")
            return "[REDACTED-CARD]"
        return raw

    redacted = _CARD_CANDIDATE.sub(_maybe_card, redacted)

    for pat, label, tag in (
        (_ROUTING_CONTEXT, "routing number", "[REDACTED-ROUTING]"),
        (_ACCOUNT_CONTEXT, "bank account number", "[REDACTED-ACCOUNT]"),
    ):
        for m in pat.finditer(redacted):
            types.add(label)
            redacted = redacted.replace(m.group(1), tag)

    return PIIScan(bool(types), sorted(types), redacted)


_REFUSAL = (
    "For your privacy, I can't process a message that appears to contain sensitive "
    "personal information ({types}). I never need that to help with college cost, aid, "
    "or loan-repayment questions — please re-send your question without it.\n\n"
    "*(This is a portfolio demo — please don't enter real personal or financial "
    "information.)*"
)


def refusal_for(types: list[str]) -> str:
    listed = ", ".join(types) if types else (
        "a Social Security or financial account number"
    )
    return _REFUSAL.format(types=listed)
