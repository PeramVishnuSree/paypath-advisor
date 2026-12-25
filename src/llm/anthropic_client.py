"""Anthropic (Claude) adapter with a tool-use loop."""
from __future__ import annotations

import inspect

from src import config
from src.llm.base import AgentResult, LLMAdapter
from src.tools.registry import ToolRegistry

MAX_TOOL_ROUNDS = 6


class AnthropicAdapter(LLMAdapter):
    def __init__(self, model_id: str, registry: ToolRegistry | None,
                 temperature: float = 0.0, model_key: str = ""):
        self.model_id = model_id
        self.registry = registry          # None => no tools (grounding OFF)
        self.temperature = temperature
        self.model_key = model_key

    def run(self, system_prompt: str, user_query: str,
            history: list[dict] | None = None) -> AgentResult:
        try:
            import anthropic
        except ImportError:
            return AgentResult(answer="", model_key=self.model_key,
                               error="anthropic package not installed")
        if not config.ANTHROPIC_API_KEY:
            return AgentResult(answer="", model_key=self.model_key,
                               error="ANTHROPIC_API_KEY not set")

        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        try:
            supports_temperature = "temperature" in inspect.signature(
                client.messages.create).parameters
        except (TypeError, ValueError):
            supports_temperature = False
        tools = self.registry.anthropic_tools() if self.registry else []
        messages = []
        for turn in history or []:  # prior conversation context (roadmap M8)
            if turn.get("role") in ("user", "assistant") and turn.get("content"):
                messages.append({"role": turn["role"], "content": turn["content"]})
        messages.append({"role": "user", "content": user_query})
        tools_called: list[str] = []
        trace: list[dict] = []

        for _ in range(MAX_TOOL_ROUNDS):
            kwargs = dict(
                model=self.model_id,
                max_tokens=1024,
                system=system_prompt,
                messages=messages,
            )
            # The anthropic SDK (2.x, Claude 5.x) removed `temperature` from
            # messages.create(); only pass it on older SDKs that still accept it.
            if supports_temperature:
                kwargs["temperature"] = self.temperature
            if tools:
                kwargs["tools"] = tools

            try:
                resp = client.messages.create(**kwargs)
            except Exception as exc:  # API / network error
                return AgentResult(answer="", tools_called=tools_called, trace=trace,
                                   model_key=self.model_key, error=str(exc))

            # Record assistant turn verbatim for the next round.
            messages.append({"role": "assistant", "content": resp.content})

            tool_uses = [b for b in resp.content if getattr(b, "type", None) == "tool_use"]
            if not tool_uses:
                text = "".join(b.text for b in resp.content
                               if getattr(b, "type", None) == "text")
                return AgentResult(answer=text.strip(), tools_called=tools_called,
                                   trace=trace, model_key=self.model_key)

            # Execute every requested tool and feed results back.
            tool_results = []
            for tu in tool_uses:
                tools_called.append(tu.name)
                result_json = self.registry.execute(tu.name, dict(tu.input))
                trace.append({"tool": tu.name, "input": dict(tu.input),
                              "result": result_json})
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": result_json,
                })
            messages.append({"role": "user", "content": tool_results})

        return AgentResult(answer="(stopped: max tool rounds reached)",
                           tools_called=tools_called, trace=trace,
                           model_key=self.model_key)
