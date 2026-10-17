"""Gradio UI for PayPath.

Besides the answer, it surfaces WHICH TOOLS FIRED for each query. That makes the
grounding visible in the demo and reinforces the routing story from the eval.

Run:  python -m src.app
"""
from __future__ import annotations

import gradio as gr

from src.agent import get_agent
from src.config import CONFIGS, DEFAULT_EVAL_CONFIGS


def respond(query: str, config_key: str):
    if not query.strip():
        return "Ask a question about college cost, aid, or loan repayment.", ""
    agent = get_agent(config_key)
    result = agent.ask(query)
    tools = ", ".join(result.tools_called) if result.tools_called else "none"
    badge = f"**Config:** {agent.cfg.label}  \n**Tools fired:** {tools}"
    if result.error:
        return f"⚠️ {result.error}", badge
    return result.answer, badge


def build_ui() -> gr.Blocks:
    choices = list(CONFIGS.keys())
    default = DEFAULT_EVAL_CONFIGS[0]
    with gr.Blocks(title="PayPath") as demo:
        gr.Markdown(
            "# PayPath\n"
            "College cost, federal aid, and loan-repayment advisor. "
            "*Presents figures and options — does not give personalized financial advice.*"
        )
        with gr.Row():
            query = gr.Textbox(label="Your question", scale=4,
                               placeholder="e.g. What's the cost of attendance at SJSU?")
            config_key = gr.Dropdown(choices=choices, value=default,
                                     label="Model / configuration", scale=1)
        ask_btn = gr.Button("Ask", variant="primary")
        answer = gr.Markdown(label="Answer")
        badge = gr.Markdown()
        ask_btn.click(respond, [query, config_key], [answer, badge])
        query.submit(respond, [query, config_key], [answer, badge])
    return demo


if __name__ == "__main__":
    build_ui().launch()
