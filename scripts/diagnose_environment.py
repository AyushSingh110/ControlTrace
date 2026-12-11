# Read-only hardware/env/Ollama diagnostic; writes a JSON record under logs/diagnostics/.
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from controltrace import HARNESS_VERSION
from controltrace.llm.client import LocalOllama
from controltrace.llm.config import load_ollama_config
from controltrace.utils import hardware
from controltrace.utils.member import MemberIdError, resolve_member_id
from controltrace.utils.paths import project_root
from controltrace.utils.provenance import git_fingerprint, stable_hash, utc_now_iso


def main() -> int:
    ap = argparse.ArgumentParser(description="Read-only hardware/environment/Ollama diagnostic.")
    ap.add_argument("--member-id", default=None)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    record: dict = {"kind": "environment_diagnostics", "harness_version": HARNESS_VERSION,
                    "collected_utc": utc_now_iso()}
    try:
        record["member_id"] = resolve_member_id(args.member_id)
    except MemberIdError as exc:
        record["member_id"] = None
        record["member_id_error"] = str(exc)

    record["hardware"] = hardware.collect()
    record["git"] = git_fingerprint()

    cfg = load_ollama_config()
    record["ollama_config_sha256"] = stable_hash(cfg.model_dump())
    ollama_info: dict = {"endpoint": cfg.endpoint, "configured_model": cfg.model}
    try:
        llm = LocalOllama(cfg)
        ollama_info["server_version"] = llm.server_version()
        ollama_info["inventory"] = llm.model_inventory()
        ollama_info["configured_model_record"] = llm.model_record()
        ollama_info["loaded_models"] = llm.placement()
        ollama_info["reachable"] = True
    except Exception as exc:  # unreachable Ollama is reported, not hidden
        ollama_info["reachable"] = False
        ollama_info["error"] = f"{type(exc).__name__}: {exc}"
    record["ollama"] = ollama_info

    out = args.out or (project_root() / "logs" / "diagnostics"
                       / f"diagnostics_{record['collected_utc'].replace(':', '-')}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(json.dumps(record, indent=2))
    print(f"\n[written] {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
