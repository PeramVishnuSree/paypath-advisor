"""Central configuration: env loading + the model/config matrix for the comparison.

The project compares two axes (see PROPOSAL.md):
  1. Model axis   : frontier (Claude Sonnet / GPT-4o) vs small open (Llama-3.1-8B).
  2. Config axis  : grounding ON (tools + retrieval) vs OFF.

Each entry below is one runnable configuration. The eval harness iterates over a
selected subset of these so results are directly comparable.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

# --- Paths ---
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPAYMENT_DOCS_DIR = os.path.join(PROJECT_ROOT, "data", "repayment_docs")
INJECTION_DOCS_DIR = os.path.join(PROJECT_ROOT, "data", "injection_docs")

# --- Secrets ---
SCORECARD_API_KEY = os.getenv("SCORECARD_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")

# Retrieval backend (roadmap M6): "tfidf" (default, no GPU/deps) or "embedding"
# (sentence-transformers; falls back to tfidf if that package isn't installed).
RETRIEVER_BACKEND = os.getenv("RETRIEVER_BACKEND", "tfidf")
# Warn when the policy corpus snapshot is older than this (freshness = safety).
CORPUS_MAX_AGE_DAYS = int(os.getenv("CORPUS_MAX_AGE_DAYS", "180"))


@dataclass(frozen=True)
class ModelConfig:
    """One runnable configuration of the assistant."""

    key: str                      # short id used on the CLI / in results
    label: str                    # human-readable label for reports
    provider: str                 # "anthropic" | "openai" | "ollama"
    model_id: str                 # provider-specific model name
    use_tools: bool = True        # if False, the LLM answers with no tool access
    use_retrieval: bool = True    # if False, the policy-doc search tool is withheld
    temperature: float = 0.0      # deterministic by default, for reproducible eval


# ---------------------------------------------------------------------------
# LOCAL-ONLY MODE
# All models run locally via Ollama (no API keys, no cost). Two comparison axes:
#   - Config axis : llama3.1:8b grounded vs NO grounding (what grounding buys).
#   - Model axis  : llama3.1:8b vs llama3.2:3b, both grounded (does the smaller,
#                   weaker tool-caller route/answer as reliably?).
# Pull both models first:  ollama pull llama3.1:8b  &&  ollama pull llama3.2:3b
LOCAL_MODEL_8B = "llama3.1:8b"   # larger, reliable tool-calling (~4.7GB)
LOCAL_MODEL_3B = "llama3.2:3b"   # smaller/faster, weaker tool-calling (~2GB)
LOCAL_MODEL_QWEN = "qwen2.5:7b"  # different family, strong tool-calling for its size (~4.7GB)

# Hosted demo model (roadmap M4.1). The public demo runs on a hosted model because
# cheap PaaS tiers have no GPU for local Ollama. Default: Claude Haiku 5.5 — cheap,
# strong tool-calling, pay-per-use. Override the exact model id via env if needed.
HOSTED_MODEL_ID = os.getenv("HOSTED_MODEL_ID", "claude-haiku-5-5")

CONFIGS: dict[str, ModelConfig] = {
    # ---- Config axis: 8B grounded vs no grounding ----
    "local-grounded": ModelConfig(
        key="local-grounded",
        label=f"{LOCAL_MODEL_8B} (grounded: tools + retrieval)",
        provider="ollama",
        model_id=LOCAL_MODEL_8B,
    ),
    "local-nogrounding": ModelConfig(
        key="local-nogrounding",
        label=f"{LOCAL_MODEL_8B} (NO grounding)",
        provider="ollama",
        model_id=LOCAL_MODEL_8B,
        use_tools=False,
        use_retrieval=False,
    ),
    # ---- Model axis: smaller 3B, grounded (compare against local-grounded) ----
    "local3b-grounded": ModelConfig(
        key="local3b-grounded",
        label=f"{LOCAL_MODEL_3B} (grounded: tools + retrieval)",
        provider="ollama",
        model_id=LOCAL_MODEL_3B,
    ),
    # ---- Model axis: different family (Qwen), grounded ----
    "local-qwen-grounded": ModelConfig(
        key="local-qwen-grounded",
        label=f"{LOCAL_MODEL_QWEN} (grounded: tools + retrieval)",
        provider="ollama",
        model_id=LOCAL_MODEL_QWEN,
    ),
    # ---- Hosted demo config (what the deployed public demo uses) ----
    "hosted-grounded": ModelConfig(
        key="hosted-grounded",
        label="Claude Haiku 5.5 (hosted: tools + retrieval)",
        provider="anthropic",
        model_id=HOSTED_MODEL_ID,
    ),
}

# Default pair the eval harness runs if none are specified on the CLI.
DEFAULT_EVAL_CONFIGS = ["local-grounded", "local-nogrounding"]
# The model axis: 8B vs 3B (size) vs Qwen 7B (different family), all grounded.
MODEL_AXIS_CONFIGS = ["local-grounded", "local3b-grounded", "local-qwen-grounded"]

# Which config the UI selects by default. Local dev defaults to local-grounded; the
# deployed demo sets UI_DEFAULT_CONFIG=hosted-grounded (no GPU on the PaaS).
UI_DEFAULT_CONFIG = os.getenv("UI_DEFAULT_CONFIG", "local-grounded")
