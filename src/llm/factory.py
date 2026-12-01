"""Build the right adapter for a ModelConfig.

LOCAL-ONLY MODE: only the 'ollama' provider is wired up right now. The Anthropic
and OpenAI adapters still exist (src/llm/anthropic_client.py,
src/llm/openai_compatible.py) but are dormant — re-enable them here when you add
hosted models back to the comparison.
"""
from __future__ import annotations

from src.config import ModelConfig
from src.llm.base import LLMAdapter
from src.llm.openai_compatible import OpenAICompatibleAdapter
from src.tools.registry import build_registry


def build_adapter(cfg: ModelConfig) -> LLMAdapter:
    registry = build_registry(use_retrieval=cfg.use_retrieval) if cfg.use_tools else None

    if cfg.provider == "ollama":
        # Ollama speaks the OpenAI-compatible API, so it reuses that adapter.
        return OpenAICompatibleAdapter(
            cfg.model_id, registry, cfg.temperature, cfg.key, provider="ollama"
        )
    raise ValueError(
        f"Only local 'ollama' models are enabled right now; got provider "
        f"'{cfg.provider}'. Re-enable hosted providers in src/llm/factory.py."
    )
