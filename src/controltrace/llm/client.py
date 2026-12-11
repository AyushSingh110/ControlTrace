from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

import httpx
import ollama

from controltrace.llm.config import OllamaConfig
from controltrace.utils.provenance import utc_now_iso

_SERVER_METRIC_KEYS = ("model", "done_reason", "total_duration", "load_duration",
                       "prompt_eval_count", "prompt_eval_duration", "eval_count", "eval_duration")


@dataclass
class AttemptRecord:
    attempt: int
    started_utc: str
    elapsed_s: float
    ok: bool
    error_type: str | None = None
    error: str | None = None


@dataclass
class ChatResult:
    ok: bool
    content: str | None
    attempts: list[AttemptRecord] = field(default_factory=list)
    server_metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LocalOllama:
    # Bound to the config's loopback endpoint; never falls back to another model or provider.
    def __init__(self, cfg: OllamaConfig):
        self.cfg = cfg
        self._client = ollama.Client(host=cfg.endpoint, timeout=cfg.request_timeout_seconds)
        self._http = httpx.Client(base_url=cfg.endpoint, timeout=10.0)

    def server_version(self) -> str:
        resp = self._http.get("/api/version")
        resp.raise_for_status()
        return resp.json()["version"]

    def model_inventory(self) -> list[dict[str, Any]]:
        return [
            {"model": m.model, "digest": m.digest, "size_bytes": m.size,
             "parameter_size": m.details.parameter_size if m.details else None,
             "quantization": m.details.quantization_level if m.details else None}
            for m in self._client.list().models
        ]

    def model_record(self, model: str | None = None) -> dict[str, Any] | None:
        model = model or self.cfg.model
        return next((m for m in self.model_inventory() if m["model"] == model), None)

    def placement(self) -> list[dict[str, Any]]:
        out = []
        for m in self._client.ps().models:
            size, vram = m.size or 0, m.size_vram or 0
            if size and vram >= size:
                proc = "GPU"
            elif vram == 0:
                proc = "CPU"
            else:
                proc = f"MIXED ({100 * vram / size:.0f}% GPU)"
            out.append({"model": m.model, "digest": m.digest, "size_bytes": size,
                        "size_vram_bytes": vram, "processor": proc,
                        "context_length": getattr(m, "context_length", None)})
        return out

    def _retryable(self) -> tuple[type[BaseException], ...]:
        kinds: tuple[type[BaseException], ...] = ()
        if "connection_error" in self.cfg.retry.retry_on:
            kinds += (httpx.ConnectError, ConnectionError)
        if "timeout" in self.cfg.retry.retry_on:
            kinds += (httpx.TimeoutException,)
        return kinds

    def chat(self, messages: list[dict[str, str]], json_schema: dict | None = None) -> ChatResult:
        result = ChatResult(ok=False, content=None)
        retryable = self._retryable()
        for attempt in range(1, self.cfg.retry.max_attempts + 1):
            started, t0 = utc_now_iso(), time.monotonic()
            try:
                resp = self._client.chat(
                    model=self.cfg.model,
                    messages=messages,
                    format=json_schema,
                    options=self.cfg.options.to_ollama_options(),
                    keep_alive=self.cfg.keep_alive,
                    stream=False,
                )
            except Exception as exc:  # every failure is recorded, none swallowed
                result.attempts.append(AttemptRecord(
                    attempt, started, time.monotonic() - t0, False, type(exc).__name__, str(exc)))
                if isinstance(exc, retryable) and attempt < self.cfg.retry.max_attempts:
                    time.sleep(self.cfg.retry.backoff_seconds)
                    continue
                return result
            result.attempts.append(AttemptRecord(attempt, started, time.monotonic() - t0, True))
            result.ok = True
            result.content = resp.message.content
            result.server_metrics = {k: getattr(resp, k, None) for k in _SERVER_METRIC_KEYS}
            return result
        return result
