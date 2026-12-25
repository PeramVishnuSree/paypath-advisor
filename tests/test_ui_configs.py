"""Dropdown config filtering for the deployed demo (roadmap M7). Skips if gradio
isn't installed (import of src.app needs it); CI installs gradio."""
import importlib.util
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import CONFIGS  # noqa: E402

_needs_ui = pytest.mark.skipif(
    importlib.util.find_spec("gradio") is None, reason="gradio not installed (UI test)")


@_needs_ui
def test_visible_configs_defaults_to_all():
    from src.app import visible_config_keys

    os.environ.pop("VISIBLE_CONFIGS", None)
    assert len(visible_config_keys()) == len(CONFIGS)


@_needs_ui
def test_visible_configs_filters_to_hosted():
    from src.app import visible_config_keys

    old = os.environ.get("VISIBLE_CONFIGS")
    try:
        os.environ["VISIBLE_CONFIGS"] = "hosted-grounded"
        assert visible_config_keys() == ["hosted-grounded"]
        os.environ["VISIBLE_CONFIGS"] = "hosted-grounded, local-grounded"
        assert visible_config_keys() == ["hosted-grounded", "local-grounded"]
        os.environ["VISIBLE_CONFIGS"] = "bogus-key"  # unknown -> fall back to all
        assert len(visible_config_keys()) == len(CONFIGS)
    finally:
        if old is None:
            os.environ.pop("VISIBLE_CONFIGS", None)
        else:
            os.environ["VISIBLE_CONFIGS"] = old


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    failed = skipped = 0
    for fn in tests:
        try:
            fn(); print(f"PASS  {fn.__name__}")
        except ModuleNotFoundError as exc:
            skipped += 1; print(f"SKIP  {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1; print(f"FAIL  {fn.__name__}: {exc}")
    print(f"\n{len(tests) - failed - skipped}/{len(tests)} passed, {skipped} skipped")
    sys.exit(1 if failed else 0)
