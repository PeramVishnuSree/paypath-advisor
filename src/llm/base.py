"""Shared types for LLM adapters.

Each adapter runs a full conversation (system prompt + user query + any tool
round-trips) and returns an AgentResult. Keeping the tool loop inside each
adapter lets each provider use its own native message format, while the
AgentResult shape is identical across providers so the eval harness is uniform.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AgentResult:
    answer: str                               # final natural-language answer
    tools_called: list[str] = field(default_factory=list)  # tool names, in order
    trace: list[dict] = field(default_factory=list)        # structured step log
    model_key: str = ""                       # which ModelConfig produced this
    error: str | None = None                  # set if the run failed

    @property
    def unique_tools(self) -> set[str]:
        return set(self.tools_called)


class LLMAdapter:
    """Interface every provider adapter implements."""

    def run(self, system_prompt: str, user_query: str,
            history: list[dict] | None = None) -> AgentResult:
        """Answer one query. ``history`` is an optional list of prior
        ``{"role": "user"|"assistant", "content": str}`` turns for multi-turn
        context (roadmap M8); None/empty means a single-turn request."""
        raise NotImplementedError
