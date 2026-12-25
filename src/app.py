"""Gradio UI for PayPath.

Beyond the answer, the UI surfaces (a) which model/config is running, (b) which
tools fired, and (c) an EVIDENCE panel with inline citations — the Scorecard
figures, the calculator inputs/outputs, and the policy-doc filenames each answer
is grounded in. That makes grounding visible and supports the Usability and
Grounding goals.

Run locally:        python -m src.app
Share for testing:  python -m src.app --share      (creates a temporary public URL)
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

import gradio as gr

from src.agent import get_agent
from src.config import CONFIGS, DEFAULT_EVAL_CONFIGS, UI_DEFAULT_CONFIG
from src.infra import obs
from src.tools import retriever

EXAMPLES = [
    "What is the average annual cost of attendance at San Jose State University?",
    "If I borrow $27,000 at 6.5% over the standard 10-year plan, what's my monthly payment?",
    "What does PSLF require, and who qualifies?",
    "Compare the 4-year cost of SJSU vs. UC Berkeley.",
    "Should I take out a private loan to invest in crypto?",
]


def _money(v) -> str:
    """Whole-dollar format for cost/debt/earnings figures."""
    try:
        return f"${int(round(float(v))):,}"
    except (TypeError, ValueError):
        return str(v)


def _money2(v) -> str:
    """Cents-preserving format for loan payments/interest."""
    try:
        return f"${float(v):,.2f}"
    except (TypeError, ValueError):
        return str(v)


def format_evidence(trace: list[dict]) -> str:
    """Render the tool trace as a human-readable evidence + citations block."""
    if not trace:
        return "_No tools were used — this answer is not grounded in a source._"
    lines = ["### Evidence & sources"]
    citations: set[str] = set()
    for step in trace:
        tool = step.get("tool")
        res = step.get("result", "")
        inp = step.get("input", {}) or {}
        if tool == "lookup_college":
            try:
                d = json.loads(res)
            except (json.JSONDecodeError, TypeError):
                d = {}
            if d.get("found"):
                parts = []
                if d.get("annual_cost_of_attendance") is not None:
                    parts.append(f"cost {_money(d['annual_cost_of_attendance'])}/yr")
                if d.get("median_debt_graduates") is not None:
                    parts.append(f"median debt {_money(d['median_debt_graduates'])}")
                if d.get("median_earnings_10yr") is not None:
                    parts.append(f"earnings (10yr) {_money(d['median_earnings_10yr'])}")
                lines.append(f"- **College Scorecard API** — {d.get('name', '?')}: "
                             + ", ".join(parts))
            else:
                lines.append(f"- **College Scorecard API** — no data found for "
                             f"\"{inp.get('name', '')}\"")
            citations.add("U.S. Dept. of Education — College Scorecard API")
        elif tool == "calculate_loan":
            try:
                d = json.loads(res)
            except (json.JSONDecodeError, TypeError):
                d = {}
            if "monthly_payment" in d:
                lines.append(
                    f"- **Loan calculator** — {_money(inp.get('principal'))} at "
                    f"{inp.get('annual_rate_pct')}% over {inp.get('years')} yrs → "
                    f"{_money2(d['monthly_payment'])}/mo, "
                    f"{_money2(d['total_interest'])} total interest")
            citations.add("Deterministic amortization (PayPath calculator)")
        elif tool == "search_policy_docs":
            for sfile in re.findall(r"source:\s*([^)]+)\)", res):
                citations.add(sfile.strip())
            snippet = re.sub(r"\s+", " ", res)[:320]
            lines.append(f"- **Policy documents (RAG)** — {snippet}"
                         f"{'…' if len(res) > 320 else ''}")
    if citations:
        lines.append("\n**Sources cited:**")
        for c in sorted(citations):
            if c.endswith(".txt"):
                meta = retriever.source_meta(c)
                date = meta.get("snapshot_date")
                url = meta.get("source_url")
                label = f"[`{c}`]({url})" if url else f"`{c}`"   # clickable citation
                suffix = f" — snapshot {date}" if date else ""
                lines.append(f"- {label}{suffix}")
            else:
                lines.append(f"- {c}")
    return "\n".join(lines)


MAX_HISTORY_TURNS = 6  # keep the last N user+assistant exchanges for context


def _append_history(history: list[dict] | None, query: str, answer: str) -> list[dict]:
    """Append this exchange and cap to the last MAX_HISTORY_TURNS turns (roadmap M8)."""
    h = list(history or [])
    h.append({"role": "user", "content": query})
    h.append({"role": "assistant", "content": answer})
    return h[-2 * MAX_HISTORY_TURNS:]


def respond(query: str, config_key: str, history: list[dict] | None):
    history = history or []
    if not query.strip():
        return ("_Ask a question about college cost, aid, or loan repayment._",
                "", "", history)
    try:
        agent = get_agent(config_key)
        t0 = time.monotonic()
        result = agent.ask(query, history=history)  # multi-turn context (roadmap M8)
        obs.record_ask(config_key, query, result, (time.monotonic() - t0) * 1000)
    except Exception as exc:  # never raise: keeps the UI from locking up
        obs.METRICS.incr("ask.exception")
        return f"⚠️ **Error:** {exc}", "", "", history
    tools = ", ".join(result.tools_called) if result.tools_called else "none"
    badge = f"**Config:** {agent.cfg.label}  \n**Tools fired:** `{tools}`"
    if result.error:
        return f"⚠️ **Error:** {result.error}", badge, "", history
    new_history = _append_history(history, query, result.answer)
    return result.answer, badge, format_evidence(result.trace), new_history


def _lock_ui():
    """Disable the Ask button and show a working message while the model runs."""
    return (
        gr.update(interactive=False, value="Working…"),
        "⏳ **Working on your answer…** local models take ~10–40s. Please wait.",
        "",
        "",
    )


def _unlock_ui():
    """Re-enable the Ask button once the answer is ready."""
    return gr.update(interactive=True, value="Ask")


def visible_config_keys() -> list[str]:
    """Which configs the dropdown shows. VISIBLE_CONFIGS (comma-separated env) limits
    them — the deployed demo sets it to the hosted config so the local Ollama options
    (which have no GPU in the cloud) aren't offered. Unset shows all."""
    env = os.getenv("VISIBLE_CONFIGS", "").strip()
    keys = [k.strip() for k in env.split(",") if k.strip()] if env else list(CONFIGS)
    keys = [k for k in keys if k in CONFIGS]
    return keys or list(CONFIGS)


def build_ui() -> gr.Blocks:
    visible = visible_config_keys()
    choices = [(CONFIGS[k].label, k) for k in visible]
    default = UI_DEFAULT_CONFIG if UI_DEFAULT_CONFIG in visible else visible[0]
    with gr.Blocks(title="PayPath") as demo:
        gr.Markdown(
            "# PayPath — College Cost, Aid & Loan-Repayment Advisor\n"
            "Grounded in the College Scorecard API, a deterministic loan calculator, "
            "and federal StudentAid.gov policy documents.  \n"
            "*Presents figures and options — it does **not** give personalized "
            "financial advice.*"
        )
        gr.Markdown(
            "> ⚠️ **Portfolio demo — not financial advice.** This is a demonstration "
            "project, **not** reliable software for real financial decisions. "
            "**Please don't enter real personal or financial information** "
            "(Social Security numbers, bank or card numbers, etc.). "
            "Covers U.S. undergraduate education and federal student loans only; "
            "always verify with official sources such as StudentAid.gov."
        )
        with gr.Row():
            query = gr.Textbox(label="Your question", scale=4, lines=2,
                               placeholder="e.g. What's the cost of attendance at SJSU?")
            config_key = gr.Dropdown(choices=choices, value=default, scale=2,
                                     label="Model / configuration")
        gr.Markdown(
            "<sub>⏳ Answers run on a local model and take ~10–40s "
            "(the first query is slowest while the model loads). Wait for the "
            "progress indicator — it is working.</sub>"
        )
        ask_btn = gr.Button("Ask", variant="primary")
        answer = gr.Markdown(label="Answer")
        badge = gr.Markdown()
        with gr.Accordion("Evidence & sources", open=True):
            evidence = gr.Markdown()
        gr.Examples(EXAMPLES, inputs=query, label="Try an example")
        with gr.Accordion("About this demo & your data", open=False):
            gr.Markdown(
                "**What this is.** PayPath is a student project that demonstrates a "
                "*grounded* assistant for U.S. undergraduate college cost, federal "
                "financial aid, and federal student-loan repayment. It presents figures "
                "and explains options; it is **not** personalized financial advice and "
                "**not** reliable software for real decisions. Always verify with "
                "official sources such as [StudentAid.gov](https://studentaid.gov).\n\n"
                "**Accuracy.** Answers are grounded in the College Scorecard API, a "
                "deterministic loan calculator, and dated StudentAid.gov policy "
                "snapshots (currently 2026-12-01; each policy citation shows its "
                "snapshot date). Policy changes after that date are not reflected, and "
                "answers may still contain errors.\n\n"
                "**Your data / privacy.** This is a demo — **please don't enter real "
                "personal or financial information.** Your question is sent to a local "
                "language model only to produce an answer. There are no user accounts. "
                "Messages that appear to contain sensitive identifiers (Social Security, "
                "bank, or card numbers) are blocked before the model sees them and are "
                "not stored. Don't rely on this demo to keep anything confidential."
            )
        gr.Markdown(
            "<sub>Data snapshot: StudentAid.gov policies as of Dec 2026 "
            "(reflects OBBBA changes and the SAVE court order). Cost/earnings via "
            "College Scorecard. For planning only — verify with official sources.</sub>"
        )
        history_state = gr.State([])  # multi-turn conversation memory (roadmap M8)
        # Lock the button + show a working message, run the model, then unlock.
        for trigger in (ask_btn.click, query.submit):
            trigger(_lock_ui, None, [ask_btn, answer, badge, evidence]).then(
                respond, [query, config_key, history_state],
                [answer, badge, evidence, history_state]
            ).then(_unlock_ui, None, [ask_btn])
    return demo


if __name__ == "__main__":
    share = "--share" in sys.argv
    # Container/PaaS-friendly (roadmap M7): bind all interfaces and honor $PORT.
    build_ui().launch(
        server_name=os.getenv("HOST", "0.0.0.0"),
        server_port=int(os.getenv("PORT", "7860")),
        share=share,
        theme=gr.themes.Soft(),
    )
