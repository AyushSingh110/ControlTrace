from __future__ import annotations

from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from controltrace.utils.paths import config_dir

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class RetryPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_attempts: int = Field(ge=1, le=5)
    backoff_seconds: float = Field(ge=0, le=60)
    # Transport failures only; invalid model output is recorded, never re-sampled.
    retry_on: list[Literal["connection_error", "timeout"]]


class GenerationOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    num_ctx: int = Field(ge=256, le=32768)
    temperature: float = Field(ge=0, le=2)
    seed: int
    num_predict: int = Field(ge=1, le=8192)

    def to_ollama_options(self) -> dict:
        return self.model_dump()


class StructuredOutputConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    mode: Literal["json_schema"]
    validate_with: Literal["pydantic_strict"]


class OllamaConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: str
    model: str
    expected_digest_prefix: str | None = None
    options: GenerationOptions
    request_timeout_seconds: float = Field(gt=0, le=600)
    keep_alive: str
    max_concurrent_requests: int = Field(ge=1, le=1)
    retry: RetryPolicy
    structured_output: StructuredOutputConfig

    @field_validator("endpoint")
    @classmethod
    def _endpoint_must_be_loopback(cls, value: str) -> str:
        # Safety control: reject (never rewrite) any non-loopback endpoint.
        parsed = urlparse(value)
        if parsed.scheme != "http":
            raise ValueError(f"endpoint must use http on loopback, got scheme {parsed.scheme!r}")
        if parsed.hostname not in LOOPBACK_HOSTS:
            raise ValueError(
                f"endpoint host {parsed.hostname!r} is not loopback; experimental inference "
                "must remain local (CLAUDE.md §8)"
            )
        return value

    @field_validator("model")
    @classmethod
    def _model_must_be_local(cls, value: str) -> str:
        # Ollama proxies "*-cloud" / ":cloud" tags to hosted inference even via a loopback endpoint.
        if "cloud" in value.split(":", 1)[-1].lower() or value.lower().endswith("cloud"):
            raise ValueError(f"model {value!r} is an Ollama cloud model; only local models allowed")
        return value


def load_ollama_config(path: Path | None = None) -> OllamaConfig:
    path = path or (config_dir() / "ollama.yaml")
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return OllamaConfig.model_validate(raw)
