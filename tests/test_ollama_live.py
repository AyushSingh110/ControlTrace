# Auto-skipped (never passed) when Ollama is unreachable or CONTROLTRACE_SKIP_LIVE_OLLAMA=1.
import pytest

from controltrace.llm import smoke
from controltrace.llm.client import LocalOllama
from controltrace.llm.config import load_ollama_config

pytestmark = pytest.mark.live_ollama


def test_server_version():
    assert LocalOllama(load_ollama_config()).server_version()


def test_configured_model_present_with_expected_digest():
    cfg = load_ollama_config()
    rec = LocalOllama(cfg).model_record()
    assert rec is not None, f"{cfg.model} not pulled"
    assert rec["digest"].startswith(cfg.expected_digest_prefix)


def test_structured_output_validates():
    llm = LocalOllama(load_ollama_config())
    result = llm.chat(smoke.build_messages(), json_schema=smoke.json_schema())
    assert result.ok, result.attempts
    parsed, err = smoke.validate(result.content)
    assert parsed is not None, err
