from __future__ import annotations

import argparse
import json
from pathlib import Path

from controltrace.evaluation.ablations import run_all
from controltrace.schema import PrivilegedGroundTruth, TraceTelemetry
from controltrace.tracing.io import read_jsonl, sha256_file
from controltrace.utils.paths import project_root
from controltrace.utils.provenance import stable_hash

SYNTHETIC = project_root() / "data" / "synthetic"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run attribution ablations A-I with grouped splits.")
    p.add_argument("--telemetry", type=Path, default=SYNTHETIC / "mock_telemetry.jsonl")
    p.add_argument("--ground-truth", type=Path, default=SYNTHETIC / "mock_ground_truth.jsonl")
    p.add_argument("--output-dir", type=Path,
                   default=project_root() / "reports" / "member_2" / "artifacts" / "fixture_smoke")
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--bootstrap", type=int, default=None)
    args = p.parse_args(argv)
    tels = read_jsonl(args.telemetry, TraceTelemetry)
    gts = read_jsonl(args.ground_truth, PrivilegedGroundTruth)
    dataset_sha = stable_hash([sha256_file(args.telemetry), sha256_file(args.ground_truth)])
    payload = run_all(tels, gts, args.output_dir, dataset_sha, seed=args.seed,
                      n_boot=args.bootstrap)
    print(json.dumps({"data_status": payload["data_status"], "n_records": len(payload["records"]),
                      "skipped": payload["skipped"], "output_dir": str(args.output_dir)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
