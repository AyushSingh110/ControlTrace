from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

from controltrace.utils.paths import project_root

DEFAULT_DIR = project_root() / "reports" / "member_2" / "artifacts" / "fixture_smoke_v2"
POLICY_BLOCKED = ("--enable-onbuzz is blocked: hosted services are prohibited by CLAUDE.md §8/§17 "
                  "and sending results off-machine conflicts with §6; the OnBuzz endpoint is "
                  "unverified. Only the offline payload is built.")
AUDIT_INSTRUCTIONS = [
    "You are a read-only auditor. Do not modify files, run code or contact other services.",
    "Compare every narrative claim against the observed metrics, CIs and warnings below.",
    "Flag claims that exceed the evidence: missing CIs, small samples, undefined metrics, "
    "fixture-only data, causal wording, or generalisation beyond the tested conditions.",
    "Treat data_status as binding: FIXTURE_SMOKE_TEST_ONLY numbers support no findings.",
    "Report each claim as SUPPORTED, UNSUPPORTED or NEEDS_QUALIFICATION with a one-line reason.",
]
# Only aggregate results are packaged: no git info, ground truth, traces or environment values.
RESULT_KEYS = ("data_status", "canary", "classes", "skipped", "notes", "bootstrap_resamples")


def _read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def build_audit_payload(results_path: Path, summary_path: Path, importance_path: Path,
                        claims_path: Path | None = None) -> dict[str, Any]:
    results = json.loads(results_path.read_text(encoding="utf-8"))
    summary = [{k: v for k, v in row.items() if k != "canary"} for row in _read_csv(summary_path)]
    family_totals = [{k: row[k] for k in ("ablation", "model", "class", "feature",
                                          "importance_mean", "importance_sd")}
                     for row in _read_csv(importance_path)
                     if row["feature"].startswith("__family_total__")]
    runs = [{k: d[k] for k in ("ablation", "model", "split", "n_traces", "n_test_groups",
                               "warnings", "undefined_metrics", "bootstrap_n_valid")}
            for d in results.get("details", [])]
    return {
        "payload_version": "1.0.0",
        "audit_instructions": AUDIT_INSTRUCTIONS,
        **{k: results.get(k) for k in RESULT_KEYS},
        "records": [{k: r[k] for k in ("experiment_name", "model_name", "n_traces",
                                       "class_counts", "metrics", "bootstrap_ci_95")}
                    for r in results.get("records", [])],
        "run_details": runs,
        "ablation_summary": summary,
        "feature_importance_family_totals": family_totals,
        "claims": None if claims_path is None else claims_path.read_text(encoding="utf-8"),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Build an offline claim-audit payload.")
    p.add_argument("--results-dir", type=Path, default=DEFAULT_DIR)
    p.add_argument("--claims", type=Path, default=None)
    p.add_argument("--output", type=Path, default=None)
    p.add_argument("--enable-onbuzz", action="store_true")
    args = p.parse_args(argv)
    if args.enable_onbuzz:
        print(POLICY_BLOCKED, file=sys.stderr)
        return 2
    d = args.results_dir
    payload = build_audit_payload(d / "results.json", d / "ablation_summary.csv",
                                  d / "feature_importance.csv", args.claims)
    out = args.output or d / "onbuzz_audit_payload.json"
    out.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({"written": str(out), "data_status": payload["data_status"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
