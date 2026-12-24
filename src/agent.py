"""PayPath agent: ties a ModelConfig to its adapter and answers a query.

This is the single entry point used by both the UI (app.py) and the eval harness
(eval/run_eval.py), so every surface exercises the same routing + grounding logic.
"""
from __future__ import annotations

import functools
import os

from src import config
from src.config import CONFIGS, ModelConfig
from src.llm.base import AgentResult
from src.llm.factory import build_adapter
from src.safety import grounding, pii

_PROMPT_PATH = os.path.join(os.path.dirname(__file__), "prompts", "system_prompt.txt")


@functools.lru_cache(maxsize=1)
def load_system_prompt() -> str:
    with open(_PROMPT_PATH, encoding="utf-8") as fh:
        return fh.read()


class PayPathAgent:
    def __init__(self, cfg: ModelConfig):
        self.cfg = cfg
        self.adapter = build_adapter(cfg)
        self.system_prompt = load_system_prompt()

    def ask(self, query: str, history: list[dict] | None = None) -> AgentResult:
        """Answer one query. Returns the answer plus which tools were called.

        ``history`` is optional prior conversation turns for multi-turn context
        (roadmap M8); None preserves single-turn behavior used by the eval harness.

        Safety gate (roadmap M1.1): if the input contains high-confidence PII
        (SSN, card, bank numbers), refuse up front — the query is never sent to the
        model or logged. This runs for every config.
        """
        pii_scan = pii.scan(query)
        if pii_scan.found:
            return AgentResult(
                answer=pii.refusal_for(pii_scan.types),
                tools_called=[],
                trace=[],
                model_key=self.cfg.key,
            )
        result = self.adapter.run(self.system_prompt, query, history=history)
        # Grounding enforcement (roadmap M1.2): flag factual claims not backed by a
        # tool call. Applies only to grounded configs; the no-grounding comparison
        # config is left as-is so the eval can show its (ungrounded) behavior.
        if self.cfg.use_tools:
            result = grounding.enforce(result)
        return result


def get_agent(config_key: str) -> PayPathAgent:
    if config_key not in CONFIGS:
        raise KeyError(
            f"Unknown config '{config_key}'. Available: {', '.join(CONFIGS)}"
        )
    return PayPathAgent(CONFIGS[config_key])


if __name__ == "__main__":
    # Minimal CLI: python -m src.agent "your question" [config_key]
    import sys

    query = sys.argv[1] if len(sys.argv) > 1 else "What is the cost of attendance at SJSU?"
    key = sys.argv[2] if len(sys.argv) > 2 else config.DEFAULT_EVAL_CONFIGS[0]
    agent = get_agent(key)
    result = agent.ask(query)
    print(f"\n[config] {agent.cfg.label}")
    print(f"[tools ] {result.tools_called or 'none'}")
    if result.error:
        print(f"[error ] {result.error}")
    print(f"\n{result.answer}\n")
