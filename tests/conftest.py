from __future__ import annotations

import os

import httpx
import pytest

from controltrace.llm.config import load_ollama_config

SKIP_ENV_VAR = "CONTROLTRACE_SKIP_LIVE_OLLAMA"


def _live_ollama_skip_reason() -> str | None:
    if os.environ.get(SKIP_ENV_VAR) == "1":
        return f"live Ollama tests disabled by {SKIP_ENV_VAR}=1"
    cfg = load_ollama_config()
    try:
        httpx.get(f"{cfg.endpoint}/api/version", timeout=3).raise_for_status()
    except Exception as exc:
        return f"local Ollama unreachable at {cfg.endpoint} ({type(exc).__name__})"
    return None


def pytest_collection_modifyitems(config, items):
    live = [item for item in items if item.get_closest_marker("live_ollama")]
    if not live:
        return
    reason = _live_ollama_skip_reason()  # probed once per session
    if reason:
        for item in live:
            item.add_marker(pytest.mark.skip(reason=reason))
