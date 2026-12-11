from __future__ import annotations

import json
import os
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any, TypeVar

import yaml
from pydantic import BaseModel

from controltrace.schema import SCHEMA_VERSION
from controltrace.utils.paths import config_dir
from controltrace.utils.provenance import file_sha256

M = TypeVar("M", bound=BaseModel)
HEADER_KEY = "_controltrace_header"


@lru_cache(maxsize=1)
def load_canary() -> str:
    with open(config_dir() / "base.yaml", encoding="utf-8") as fh:
        canary = yaml.safe_load(fh)["canary_string"]
    if not isinstance(canary, str) or "canary GUID" not in canary:
        raise ValueError("configs/base.yaml canary_string is missing or malformed")
    return canary


def _dumps(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def write_jsonl(path: Path, records: Iterable[BaseModel], *, header: bool = True) -> int:
    records = list(records)
    kinds = {type(r).__name__ for r in records}
    if len(kinds) > 1:
        raise TypeError(f"one record type per file, got {sorted(kinds)}")
    lines = []
    if header:
        lines.append(_dumps({HEADER_KEY: {"canary": load_canary(),
                                          "record_type": kinds.pop() if kinds else None,
                                          "schema_version": SCHEMA_VERSION}}))
    lines.extend(_dumps(r.model_dump(mode="json")) for r in records)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("".join(line + "\n" for line in lines))
    os.replace(tmp, path)
    return len(records)


def read_jsonl(path: Path, model: type[M], *, header: bool = True) -> list[M]:
    with open(path, encoding="utf-8") as fh:
        lines = [ln for ln in fh.read().split("\n") if ln.strip()]
    if header:
        if not lines:
            raise ValueError(f"{path}: missing header line")
        meta = json.loads(lines[0]).get(HEADER_KEY)
        if not isinstance(meta, dict) or meta.get("canary") != load_canary():
            raise ValueError(f"{path}: header missing or canary mismatch")
        if meta.get("record_type") not in (model.__name__, None):
            raise ValueError(f"{path}: holds {meta.get('record_type')}, not {model.__name__}")
        lines = lines[1:]
    out = []
    for n, line in enumerate(lines, start=2 if header else 1):
        try:
            out.append(model.model_validate_json(line))
        except ValueError as exc:
            raise ValueError(f"{path}:{n}: invalid {model.__name__}: {exc}") from exc
    return out


def sha256_file(path: Path) -> str:
    return file_sha256(path)
