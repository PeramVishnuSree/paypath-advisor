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


# ---------------------------------------------------------------------------
# LOCAL-ONLY MODE (current phase)
# Only local Ollama models are enabled. Anthropic/OpenAI are intentionally left
# out of the comparison for now. To try a different local model, change this ONE
# line and re-pull it with `ollama pull <name>`:
#   - "llama3.1:8b"  reliable tool-calling, ~4.7GB  (good starting point)
#   - "llama3.2:3b"  smaller/faster, weaker tool-calling (the harder-mode test)
#   - "qwen2.5:7b"   strong tool-calling for its size
LOCAL_MODEL = "llama3.1:8b"

# We start with ONE model and compare it against itself with grounding ON vs OFF.
# That is a valid, fully-local two-configuration comparison (the "config axis").
# Later you can add a second model here for the model-size axis.
CONFIGS: dict[str, ModelConfig] = {
    "local-grounded": ModelConfig(
        key="local-grounded",
        label=f"{LOCAL_MODEL} (grounded: tools + retrieval)",
        provider="ollama",
        model_id=LOCAL_MODEL,
    ),
    "local-nogrounding": ModelConfig(
        key="local-nogrounding",
        label=f"{LOCAL_MODEL} (NO grounding)",
        provider="ollama",
        model_id=LOCAL_MODEL,
        use_tools=False,
        use_retrieval=False,
    ),
}

# Default pair the eval harness runs if none are specified on the CLI.
DEFAULT_EVAL_CONFIGS = ["local-grounded", "local-nogrounding"]
