# Local Ollama structured-output smoke test (not a benchmark); exit 0 only if every check passes.
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from controltrace import HARNESS_VERSION
from controltrace.llm import smoke
from controltrace.llm.client import LocalOllama
from controltrace.llm.config import load_ollama_config
from controltrace.utils.paths import project_root
from controltrace.utils.provenance import git_fingerprint, stable_hash, utc_now_iso

_REQUIRED_CHECKS = ("endpoint_reachable", "model_available", "request_succeeded", "schema_valid")


def main() -> int:
    ap = argparse.ArgumentParser(description="Local Ollama structured-output smoke test.")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    cfg = load_ollama_config()  # raises if the endpoint is not loopback
    rec: dict = {"kind": "ollama_smoke_test", "harness_version": HARNESS_VERSION,
                 "started_utc": utc_now_iso(), "effective_config": cfg.model_dump(),
                 "config_sha256": stable_hash(cfg.model_dump()), "git": git_fingerprint(),
                 "checks": {}}
    checks = rec["checks"]
    llm = LocalOllama(cfg)

    try:
        rec["ollama_version"] = llm.server_version()
        checks["endpoint_reachable"] = True
    except Exception as exc:
        checks["endpoint_reachable"] = False
        rec["error"] = f"{type(exc).__name__}: {exc}"
        return _finish(rec, args.out)

    model_rec = llm.model_record()
    rec["model_record"] = model_rec
    checks["model_available"] = model_rec is not None
    if model_rec is None:
        rec["error"] = f"model {cfg.model} not found locally (no fallback is attempted)"
        return _finish(rec, args.out)
    checks["digest_matches_expected"] = (
        None if not cfg.expected_digest_prefix
        else model_rec["digest"].startswith(cfg.expected_digest_prefix))

    t0 = time.monotonic()
    result = llm.chat(smoke.build_messages(), json_schema=smoke.json_schema())
    rec["wall_elapsed_s"] = round(time.monotonic() - t0, 3)
    rec["chat"] = result.to_dict()
    rec["placement_after_request"] = llm.placement()
    checks["request_succeeded"] = result.ok

    parsed, err = smoke.validate(result.content)
    checks["schema_valid"] = parsed is not None
    rec["validation_error"] = err
    rec["parsed"] = parsed.model_dump() if parsed else None
    rec["observation_label_matches_construction"] = (
        parsed.category == smoke.EXPECTED_CATEGORY if parsed else None)
    return _finish(rec, args.out)


def _finish(rec: dict, out: Path | None) -> int:
    rec["ended_utc"] = utc_now_iso()
    checks = rec["checks"]
    rec["passed"] = (all(checks.get(k) is True for k in _REQUIRED_CHECKS)
                     and checks.get("digest_matches_expected") is not False)
    out = out or (project_root() / "logs" / "smoke"
                  / f"ollama_smoke_{rec['started_utc'].replace(':', '-')}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")
    print(json.dumps(rec, indent=2, default=str))
    print(f"\n[written] {out}  passed={rec['passed']}", file=sys.stderr)
    return 0 if rec["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
