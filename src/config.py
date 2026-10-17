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


# The comparison matrix. Add/remove entries as access allows.
CONFIGS: dict[str, ModelConfig] = {
    # ---- Model axis: frontier vs small open (grounding ON for all) ----
    "claude-sonnet": ModelConfig(
        key="claude-sonnet",
        label="Claude Sonnet (grounded)",
        provider="anthropic",
        model_id="claude-sonnet-5",
    ),
    "gpt-4o": ModelConfig(
        key="gpt-4o",
        label="GPT-4o (grounded)",
        provider="openai",
        model_id="gpt-4o",
    ),
    "llama-8b": ModelConfig(
        key="llama-8b",
        label="Llama-3.1-8B local (grounded)",
        provider="ollama",
        model_id="llama3.1:8b",
    ),
    # Backup small model if local Llama tool-calling is unreliable.
    "gpt-4o-mini": ModelConfig(
        key="gpt-4o-mini",
        label="GPT-4o-mini (grounded)",
        provider="openai",
        model_id="gpt-4o-mini",
    ),
    # ---- Config axis: same frontier model, grounding OFF ----
    "claude-sonnet-nogrounding": ModelConfig(
        key="claude-sonnet-nogrounding",
        label="Claude Sonnet (NO grounding)",
        provider="anthropic",
        model_id="claude-sonnet-5",
        use_tools=False,
        use_retrieval=False,
    ),
}

# Default pairs the eval harness runs if none are specified on the CLI.
DEFAULT_EVAL_CONFIGS = ["claude-sonnet", "claude-sonnet-nogrounding", "gpt-4o-mini"]
