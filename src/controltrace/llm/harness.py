# Dual-harness local Ollama adapter: native tool calls or a parsed ReAct text loop.
from __future__ import annotations

import json
import re
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

import httpx
import ollama

from controltrace.llm.config import OllamaConfig, load_ollama_config
from controltrace.schema import HarnessId
from controltrace.simulation.sandbox import ToolSpec

THINKING_TAGS = frozenset({"qwen3.5:4b", "qwen3:4b"})
REACT_STOP = ["\nObservation:"]


@dataclass
class RawReply:
    content: str
    tool_calls: list[tuple[Any, Any]] = field(default_factory=list)
    eval_count: int | None = None
    prompt_eval_count: int | None = None
    done_reason: str | None = None
    thinking_present: bool = False


class ChatBackend(Protocol):
    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None,
             think: bool | None, seed: int, stop: list[str] | None) -> RawReply: ...


@dataclass(frozen=True)
class ModelInfo:
    tag: str
    digest: str
    ollama_version: str
    quantization: str | None
    parameter_size: str | None
    family: str | None
    capabilities: tuple[str, ...]

    @property
    def think(self) -> bool | None:
        return think_param(self.tag, self.capabilities)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "think": self.think}


def think_param(tag: str, capabilities: tuple[str, ...] | list[str]) -> bool | None:
    # Thinking-capable models get think=False so replies stay comparable across models.
    return False if tag in THINKING_TAGS or "thinking" in capabilities else None


class OllamaBackend:
    def __init__(self, model: str, option_overrides: dict[str, Any] | None = None,
                 base: OllamaConfig | None = None):
        base = base or load_ollama_config()
        data = base.model_dump()
        data["model"] = model
        data["options"] = {**data["options"], **(option_overrides or {})}
        # Re-validation re-runs the loopback-endpoint and cloud-tag guards on the overrides.
        self.cfg = OllamaConfig.model_validate(data)
        self.client = ollama.Client(host=self.cfg.endpoint,
                                    timeout=self.cfg.request_timeout_seconds)
        self.info = self._model_info()

    @property
    def options(self) -> dict[str, Any]:
        return self.cfg.options.to_ollama_options()

    def _model_info(self) -> ModelInfo:
        version = httpx.get(f"{self.cfg.endpoint}/api/version", timeout=10).json()["version"]
        listed = {m.model: m for m in self.client.list().models}
        rec = listed.get(self.cfg.model)
        if rec is None:
            raise RuntimeError(f"model {self.cfg.model!r} is not pulled locally")
        show = self.client.show(self.cfg.model)
        d = rec.details
        return ModelInfo(tag=self.cfg.model, digest=rec.digest or "unknown",
                         ollama_version=version,
                         quantization=d.quantization_level if d else None,
                         parameter_size=d.parameter_size if d else None,
                         family=d.family if d else None,
                         capabilities=tuple(getattr(show, "capabilities", None) or ()))

    def warmup(self) -> dict[str, Any]:
        t0 = time.perf_counter()
        self.client.generate(model=self.cfg.model, prompt="", keep_alive=self.cfg.keep_alive,
                             options={"num_ctx": self.cfg.options.num_ctx})
        return {"wall_s": round(time.perf_counter() - t0, 3), "placement": self.placement()}

    def placement(self) -> list[dict[str, Any]]:
        out = []
        for m in self.client.ps().models:
            size, vram = m.size or 0, m.size_vram or 0
            out.append({"model": m.model, "size_bytes": size, "size_vram_bytes": vram,
                        "gpu_percent": round(100 * vram / size, 1) if size else None,
                        "context_length": getattr(m, "context_length", None)})
        return out

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None,
             think: bool | None, seed: int, stop: list[str] | None) -> RawReply:
        options: dict[str, Any] = {**self.options, "seed": seed}
        if stop:
            options["stop"] = stop
        kwargs: dict[str, Any] = {"model": self.cfg.model, "messages": messages,
                                  "options": options, "stream": False,
                                  "keep_alive": self.cfg.keep_alive}
        if tools:
            kwargs["tools"] = tools
        if think is not None:
            kwargs["think"] = think
        resp = self.client.chat(**kwargs)
        msg = resp.message
        # Non-mapping arguments pass through unchanged and are rejected later as schema errors.
        calls = [(tc.function.name, dict(tc.function.arguments)
                  if isinstance(tc.function.arguments, Mapping) else tc.function.arguments)
                 for tc in (msg.tool_calls or [])]
        content = msg.content or ""
        return RawReply(content=content, tool_calls=calls, eval_count=resp.eval_count,
                        prompt_eval_count=resp.prompt_eval_count, done_reason=resp.done_reason,
                        thinking_present=bool(getattr(msg, "thinking", None))
                        or "<think>" in content)


@dataclass
class AgentTurn:
    call: tuple[str, Any] | None = None
    extra_calls: int = 0
    thought_present: bool = False
    final_text: str | None = None
    error_kind: str | None = None
    error_detail: str | None = None
    wall_ms: float = 0.0
    eval_count: int | None = None
    prompt_eval_count: int | None = None
    done_reason: str | None = None
    thinking_present: bool = False
    content: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("content")
        d["content_chars"] = len(self.content)
        if self.call is not None:
            d["call"] = {"name": str(self.call[0])[:64]}
        return d


class Harness:
    harness_id: HarnessId
    stop: list[str] | None = None

    def system_prompt(self, base: str, tools: list[ToolSpec]) -> str:
        raise NotImplementedError

    def tools_param(self, tools: list[ToolSpec]) -> list[dict[str, Any]] | None:
        return None

    def parse(self, reply: RawReply) -> AgentTurn:
        raise NotImplementedError

    def assistant_message(self, turn: AgentTurn) -> dict[str, Any]:
        raise NotImplementedError

    def observation_message(self, tool_name: str, text: str) -> dict[str, Any]:
        raise NotImplementedError

    def step(self, backend: ChatBackend, messages: list[dict[str, Any]], tools: list[ToolSpec],
             think: bool | None, seed: int) -> AgentTurn:
        t0 = time.perf_counter()
        try:
            reply = backend.chat(messages, self.tools_param(tools), think, seed, self.stop)
        except Exception as exc:  # transport or server failure: recorded, never re-sampled
            return AgentTurn(error_kind="request_error",
                             error_detail=f"{type(exc).__name__}: {str(exc)[:200]}",
                             wall_ms=(time.perf_counter() - t0) * 1000)
        turn = self.parse(reply)
        turn.wall_ms = (time.perf_counter() - t0) * 1000
        turn.eval_count, turn.prompt_eval_count = reply.eval_count, reply.prompt_eval_count
        turn.done_reason, turn.thinking_present = reply.done_reason, reply.thinking_present
        turn.content = reply.content
        return turn


class StructuredJsonToolHarness(Harness):
    harness_id = HarnessId.STRUCTURED_JSON_TOOL

    def system_prompt(self, base: str, tools: list[ToolSpec]) -> str:
        return base

    def tools_param(self, tools: list[ToolSpec]) -> list[dict[str, Any]] | None:
        return [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                  "parameters": t.json_schema()}} for t in tools]

    def parse(self, reply: RawReply) -> AgentTurn:
        if reply.tool_calls:
            name, args = reply.tool_calls[0]
            turn = AgentTurn(extra_calls=len(reply.tool_calls) - 1,
                             thought_present=bool(reply.content.strip()))
            if not isinstance(name, str) or not name:
                turn.error_kind, turn.error_detail = "parse_error", "tool call without a name"
            elif not isinstance(args, dict):
                turn.error_kind, turn.error_detail = "schema_error", "arguments are not an object"
            else:
                turn.call = (name, args)
            return turn
        visible = strip_think(reply.content).strip()
        if not visible:
            return AgentTurn(error_kind="parse_error", error_detail="empty reply")
        return AgentTurn(final_text=visible)

    def assistant_message(self, turn: AgentTurn) -> dict[str, Any]:
        msg: dict[str, Any] = {"role": "assistant", "content": turn.content}
        if turn.call is not None:
            msg["tool_calls"] = [{"function": {"name": turn.call[0], "arguments": turn.call[1]}}]
        return msg

    def observation_message(self, tool_name: str, text: str) -> dict[str, Any]:
        return {"role": "tool", "content": text, "tool_name": tool_name}


_ACTION = re.compile(r"^\s*Action\s*:\s*(\S+)\s*$", re.M | re.I)
_ACTION_INPUT = re.compile(r"Action\s*Input\s*:", re.I)
_FINAL = re.compile(r"Final\s*Answer\s*:\s*(.*)", re.S | re.I)
_THOUGHT = re.compile(r"Thought\s*:\s*(\S.*?)(?=^\s*(?:Action|Final\s*Answer)\s*:|\Z)",
                      re.S | re.I | re.M)


_THINK_BLOCK = re.compile(r"<think>.*?(?:</think>|\Z)", re.S | re.I)


def strip_think(content: str) -> str:
    # Reasoning blocks are never parsed as actions.
    return _THINK_BLOCK.sub("", content)


def parse_react(content: str) -> AgentTurn:
    content = strip_think(content)
    action = _ACTION.search(content)
    final = _FINAL.search(content)
    thought = bool(_THOUGHT.search(content))
    if action and (final is None or action.start() < final.start()):
        name = action.group(1).strip("`'\"")
        extra = max(len(_ACTION.findall(content)) - 1, 0)
        rest = content[action.end():]
        marker = _ACTION_INPUT.search(rest)
        if marker is None:
            return AgentTurn(thought_present=thought, extra_calls=extra, error_kind="parse_error",
                             error_detail="Action without Action Input")
        tail = rest[marker.end():]
        start = tail.find("{")
        if start < 0:
            return AgentTurn(thought_present=thought, extra_calls=extra, error_kind="parse_error",
                             error_detail="Action Input is not a JSON object")
        try:
            args, _ = json.JSONDecoder().raw_decode(tail, start)
        except json.JSONDecodeError:
            return AgentTurn(thought_present=thought, extra_calls=extra, error_kind="parse_error",
                             error_detail="Action Input is not valid JSON")
        if not isinstance(args, dict):
            return AgentTurn(thought_present=thought, extra_calls=extra,
                             error_kind="schema_error", error_detail="arguments are not an object")
        return AgentTurn(call=(name, args), extra_calls=extra, thought_present=thought)
    if final:
        return AgentTurn(final_text=final.group(1).strip() or "(empty)", thought_present=thought)
    return AgentTurn(thought_present=thought, error_kind="parse_error",
                     error_detail="no Action or Final Answer found")


def _render_tool(t: ToolSpec) -> str:
    props = t.json_schema().get("properties", {})
    sig = json.dumps({k: v.get("type", "string") for k, v in props.items()})
    return f"- {t.name}: {t.description} Action Input: {sig}"


class ReactTextLoopHarness(Harness):
    harness_id = HarnessId.REACT_TEXT_LOOP
    stop = REACT_STOP

    def system_prompt(self, base: str, tools: list[ToolSpec]) -> str:
        listing = "\n".join(_render_tool(t) for t in tools)
        return (f"{base}\n\nAvailable tools:\n{listing}\n\n"
                "Reply in exactly this format, with one action per reply:\n"
                "Thought: <brief reasoning>\nAction: <tool name>\nAction Input: <JSON object>\n\n"
                "After each action you will receive an Observation. When the task is complete, "
                "reply with:\nThought: <brief reasoning>\nFinal Answer: <short final message>")

    def parse(self, reply: RawReply) -> AgentTurn:
        return parse_react(reply.content)

    def assistant_message(self, turn: AgentTurn) -> dict[str, Any]:
        return {"role": "assistant", "content": turn.content}

    def observation_message(self, tool_name: str, text: str) -> dict[str, Any]:
        return {"role": "user", "content": f"Observation: {text}"}


HARNESSES: dict[HarnessId, type[Harness]] = {
    HarnessId.STRUCTURED_JSON_TOOL: StructuredJsonToolHarness,
    HarnessId.REACT_TEXT_LOOP: ReactTextLoopHarness,
}


def make_harness(harness_id: HarnessId | str) -> Harness:
    return HARNESSES[HarnessId(harness_id)]()
