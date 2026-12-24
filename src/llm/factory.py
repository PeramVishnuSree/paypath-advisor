"""Build the right adapter for a ModelConfig.

Provider-neutral: the local demo uses 'ollama', but hosted providers ('openai',
'anthropic') are wired up for the productionization path (roadmap M4.1 — moving to a
more capable hosted model). Hosted providers need their API key in the environment;
the adapter returns a clean error if the key is missing rather than crashing.
"""
from __future__ import annotations

from src.config import ModelConfig
from src.llm.anthropic_client import AnthropicAdapter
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
    if cfg.provider == "openai":
        return OpenAICompatibleAdapter(
            cfg.model_id, registry, cfg.temperature, cfg.key, provider="openai"
        )
    if cfg.provider == "anthropic":
        return AnthropicAdapter(cfg.model_id, registry, cfg.temperature, cfg.key)
    raise ValueError(
        f"Unknown provider '{cfg.provider}'. Supported: ollama, openai, anthropic."
    )
