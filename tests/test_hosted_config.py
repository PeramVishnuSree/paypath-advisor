"""Hosted-model config wiring (roadmap M4.1). No network/model call is made."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import config  # noqa: E402
from src.agent import get_agent  # noqa: E402
from src.config import CONFIGS  # noqa: E402
from src.llm.factory import build_adapter  # noqa: E402


def test_hosted_config_exists_and_uses_anthropic():
    cfg = CONFIGS["hosted-grounded"]
    assert cfg.provider == "anthropic"
    assert cfg.model_id == config.HOSTED_MODEL_ID
    assert cfg.use_tools and cfg.use_retrieval


def test_factory_builds_anthropic_adapter_for_hosted():
    adapter = build_adapter(CONFIGS["hosted-grounded"])
    assert type(adapter).__name__ == "AnthropicAdapter"


def test_hosted_ask_without_key_errors_gracefully(monkeypatch=None):
    # No ANTHROPIC_API_KEY (and/or anthropic pkg absent) -> clean error, no crash/network.
    old = config.ANTHROPIC_API_KEY
    config.ANTHROPIC_API_KEY = ""
    try:
        result = get_agent("hosted-grounded").ask("What does PSLF require?")
        assert result.error  # surfaced as data, not an exception
        assert "key" in result.error.lower() or "anthropic" in result.error.lower()
    finally:
        config.ANTHROPIC_API_KEY = old


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in tests:
        try:
            fn(); print(f"PASS  {fn.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1; print(f"FAIL  {fn.__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
