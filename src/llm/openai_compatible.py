"""OpenAI-compatible adapter — serves both OpenAI (GPT-4o/mini) and local Ollama.

Ollama exposes an OpenAI-compatible endpoint at /v1, so the same tool-calling
loop drives the frontier GPT models and the local Llama model; only the base_url
and api_key differ. This keeps the small-vs-frontier comparison on identical code.
"""
from __future__ import annotations

import json

from src import config
from src.llm.base import AgentResult, LLMAdapter
from src.tools.registry import ToolRegistry

MAX_TOOL_ROUNDS = 6


class OpenAICompatibleAdapter(LLMAdapter):
    def __init__(self, model_id: str, registry: ToolRegistry | None,
                 temperature: float = 0.0, model_key: str = "",
                 provider: str = "openai"):
        self.model_id = model_id
        self.registry = registry
        self.temperature = temperature
        self.model_key = model_key
        self.provider = provider          # "openai" | "ollama"

    def _client(self):
        from openai import OpenAI

        if self.provider == "ollama":
            # Ollama ignores the key but the SDK requires a non-empty string.
            return OpenAI(base_url=config.OLLAMA_BASE_URL, api_key="ollama")
        return OpenAI(api_key=config.OPENAI_API_KEY)

    def run(self, system_prompt: str, user_query: str,
            history: list[dict] | None = None) -> AgentResult:
        try:
            import openai  # noqa: F401
        except ImportError:
            return AgentResult(answer="", model_key=self.model_key,
                               error="openai package not installed")
        if self.provider == "openai" and not config.OPENAI_API_KEY:
            return AgentResult(answer="", model_key=self.model_key,
                               error="OPENAI_API_KEY not set")

        client = self._client()
        tools = self.registry.openai_tools() if self.registry else None
        messages = [{"role": "system", "content": system_prompt}]
        for turn in history or []:  # prior conversation context (roadmap M8)
            if turn.get("role") in ("user", "assistant") and turn.get("content"):
                messages.append({"role": turn["role"], "content": turn["content"]})
        messages.append({"role": "user", "content": user_query})
        tools_called: list[str] = []
        trace: list[dict] = []

        for _ in range(MAX_TOOL_ROUNDS):
            kwargs = dict(model=self.model_id, messages=messages,
                          temperature=self.temperature)
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"

            try:
                resp = client.chat.completions.create(**kwargs)
            except Exception as exc:
                return AgentResult(answer="", tools_called=tools_called, trace=trace,
                                   model_key=self.model_key, error=str(exc))

            msg = resp.choices[0].message
            if not getattr(msg, "tool_calls", None):
                return AgentResult(answer=(msg.content or "").strip(),
                                   tools_called=tools_called, trace=trace,
                                   model_key=self.model_key)

            # Append the assistant message (with its tool calls) then each result.
            # content must be a string, not None: Ollama's chat template mishandles
            # a null-content assistant turn and the model then hallucinates a tool
            # error on the next turn.
            messages.append({
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [tc.model_dump() for tc in msg.tool_calls],
            })
            for tc in msg.tool_calls:
                name = tc.function.name
                tools_called.append(name)
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                result_json = self.registry.execute(name, args)
                trace.append({"tool": name, "input": args, "result": result_json})
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result_json,
                })

        return AgentResult(answer="(stopped: max tool rounds reached)",
                           tools_called=tools_called, trace=trace,
                           model_key=self.model_key)
