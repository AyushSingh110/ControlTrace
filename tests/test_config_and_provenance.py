import pytest
import yaml
from pydantic import ValidationError

from controltrace.llm.config import OllamaConfig, load_ollama_config
from controltrace.utils.paths import config_dir
from controltrace.utils.provenance import _git, git_fingerprint, stable_hash, utc_now_iso


def test_ollama_config_loads_with_expected_defaults():
    cfg = load_ollama_config()
    assert cfg.endpoint == "http://127.0.0.1:11434"
    assert cfg.model == "qwen2.5:3b"
    assert cfg.options.num_ctx == 2048
    assert cfg.options.temperature == 0
    assert cfg.options.seed == 42
    assert cfg.options.num_predict == 256
    assert cfg.max_concurrent_requests == 1


@pytest.mark.parametrize("endpoint", [
    "http://0.0.0.0:11434", "http://192.168.1.5:11434", "https://api.example.com",
    "http://ollama.com:11434",
])
def test_non_loopback_endpoint_rejected(endpoint):
    raw = yaml.safe_load((config_dir() / "ollama.yaml").read_text(encoding="utf-8"))
    raw["endpoint"] = endpoint
    with pytest.raises(ValidationError):
        OllamaConfig.model_validate(raw)


@pytest.mark.parametrize("model", ["gpt-oss:120b-cloud", "deepseek-v3.1:671b-cloud", "x:cloud"])
def test_ollama_cloud_models_rejected(model):
    raw = yaml.safe_load((config_dir() / "ollama.yaml").read_text(encoding="utf-8"))
    raw["model"] = model
    with pytest.raises(ValidationError):
        OllamaConfig.model_validate(raw)


def test_unknown_config_keys_rejected():
    raw = yaml.safe_load((config_dir() / "ollama.yaml").read_text(encoding="utf-8"))
    raw["fallback_provider"] = "cloud"
    with pytest.raises(ValidationError):
        OllamaConfig.model_validate(raw)


def test_stable_hash_is_order_independent():
    assert stable_hash({"a": 1, "b": [1, 2]}) == stable_hash({"b": [1, 2], "a": 1})
    assert stable_hash({"a": 1}) != stable_hash({"a": 2})


def test_utc_timestamp_format():
    ts = utc_now_iso()
    assert ts.endswith("Z") and "T" in ts


def test_git_fingerprint_is_read_only_and_tolerates_no_commits():
    info = git_fingerprint()
    assert set(info) >= {"git_available", "commit", "dirty", "working_tree_sha256"}
    if info["git_available"]:
        assert info["working_tree_sha256"] is None or len(info["working_tree_sha256"]) == 64


@pytest.mark.parametrize("sub", ["add", "commit", "push", "reset", "checkout", "clean"])
def test_mutating_git_subcommands_are_refused(sub, tmp_path):
    with pytest.raises(PermissionError):
        _git(sub, cwd=tmp_path)
