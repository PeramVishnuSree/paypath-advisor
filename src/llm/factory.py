"""Build the right adapter for a ModelConfig."""
from __future__ import annotations

from src.config import ModelConfig
from src.llm.anthropic_client import AnthropicAdapter
from src.llm.base import LLMAdapter
from src.llm.openai_compatible import OpenAICompatibleAdapter
from src.tools.registry import build_registry


def build_adapter(cfg: ModelConfig) -> LLMAdapter:
    registry = build_registry(use_retrieval=cfg.use_retrieval) if cfg.use_tools else None

    if cfg.provider == "anthropic":
        return AnthropicAdapter(cfg.model_id, registry, cfg.temperature, cfg.key)
    if cfg.provider in ("openai", "ollama"):
        return OpenAICompatibleAdapter(
            cfg.model_id, registry, cfg.temperature, cfg.key, provider=cfg.provider
        )
    raise ValueError(f"unknown provider: {cfg.provider}")
