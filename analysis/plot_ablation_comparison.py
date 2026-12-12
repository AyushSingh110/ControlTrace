from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from controltrace.evaluation.ablations import (  # noqa: E402
    ASSUMED_TIMING_NOTE,
    PRIMARY,
    display_name,
)
from controltrace.evaluation.data_status import status_banner  # noqa: E402
from controltrace.tracing.io import load_canary  # noqa: E402
from controltrace.utils.paths import project_root  # noqa: E402

EXPERIMENTAL = "EXPERIMENTAL_DATA"
# Validated default categorical slots 1-3 (blue, orange, aqua), fixed order LR, RF, Adaption.
MODEL_COLORS = {"logreg": "#257de0", "random_forest": "#f47230", "adaption": "#00b894"}
MODEL_LABELS = {"logreg": "Logistic regression", "random_forest": "Random forest",
                "adaption": "Adaption (fine-tuned)"}
INK, MUTED, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
METRICS = (("macro_f1", "Macro-F1 (4-class)"),
           ("ew_benign_only_auroc", "Early-warning AUROC, benign-only negatives"))
DEFAULT_DIR = project_root() / "reports" / "member_2" / "artifacts" / "fixture_smoke_v3"


def banner(data_status: str) -> str:
    return status_banner(data_status)


def primary_ablations(results: dict) -> set[str] | None:
    # Older results.json files carry no task field; then every ablation is primary.
    details = results.get("details", [])
    if not details or "task" not in details[0]:
        return None
    return {d["ablation"] for d in details if d["task"] == PRIMARY}


def load_rows(results: dict) -> list[dict]:
    rows, keep = [], primary_ablations(results)
    for rec in results["records"]:
        ablation = rec["experiment_name"].split("::", 1)[1]
        if keep is not None and ablation not in keep:
            continue
        for key, _ in METRICS:
            ci = rec.get("bootstrap_ci_95", {}).get(key)
            value = rec["metrics"].get(key)
            rows.append({"ablation": ablation, "model": rec["model_name"], "metric": key,
                         "value": None if value is None or math.isnan(value) else value,
                         "ci_low": None if not ci else ci[0], "ci_high": None if not ci else ci[1]})
    return rows


def plot(rows: list[dict], data_status: str, path: Path) -> None:
    ablations = list(dict.fromkeys(r["ablation"] for r in rows))
    models = [m for m in MODEL_COLORS if any(r["model"] == m for r in rows)]
    fig, axes = plt.subplots(1, len(METRICS), figsize=(13, 0.42 * len(ablations) + 2.2),
                             sharey=True)
    offsets = {m: (i - (len(models) - 1) / 2) * 0.24 for i, m in enumerate(models)}
    for ax, (key, title) in zip(axes, METRICS, strict=True):
        for m in models:
            for y, a in enumerate(ablations):
                r = next((r for r in rows if r["ablation"] == a and r["model"] == m
                          and r["metric"] == key), None)
                if r is None or r["value"] is None:
                    ax.text(0.01, y + offsets[m], "undefined", fontsize=7, color=MUTED,
                            va="center", transform=ax.get_yaxis_transform())
                    continue
                if r["ci_low"] is not None:
                    ax.hlines(y + offsets[m], r["ci_low"], r["ci_high"], color=MODEL_COLORS[m],
                              linewidth=2)
                ax.plot(r["value"], y + offsets[m], "o", markersize=7, color=MODEL_COLORS[m],
                        markeredgecolor="white", markeredgewidth=1.5,
                        label=MODEL_LABELS[m] if y == 0 else None)
        ax.set_xlim(0, 1.02)
        ax.set_title(title, fontsize=11, color=INK, loc="left")
        ax.grid(True, axis="x", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#cccccc")
        ax.tick_params(colors=MUTED)
    axes[0].set_yticks(range(len(ablations)), [display_name(a) for a in ablations], fontsize=8,
                       color=INK)
    axes[0].invert_yaxis()
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, fontsize=9, ncol=len(models),
               loc="upper right", bbox_to_anchor=(0.99, 0.995), labelcolor=INK)
    fig.suptitle("Primary task (validated labels): A–J, shortcut baselines S1–S3 and "
                 "scenario-held-out rows; point estimate with 95% group-bootstrap CI"
                 + banner(data_status), fontsize=10, color=INK, x=0.01, ha="left")
    fig.text(0.01, 0.003, f"assumed_human_delay = {ASSUMED_TIMING_NOTE}. S1–S3 quantify "
             "shortcuts; a high shortcut score is not a detector.", fontsize=7.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.025, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, metadata={"Description": load_canary()})
    plt.close(fig)


def write_table(rows: list[dict], data_status: str, canary: str, path: Path) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["data_status", "canary", "ablation", "display_name", "model", "metric",
                    "value", "ci_low", "ci_high"])
        for r in rows:
            w.writerow([data_status, canary, r["ablation"], display_name(r["ablation"]),
                        r["model"], r["metric"],
                        *("" if r[k] is None else f"{r[k]:.4f}" for k in
                          ("value", "ci_low", "ci_high"))])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Plot Macro-F1 and benign-only EW AUROC across A–J.")
    p.add_argument("--results", type=Path, default=DEFAULT_DIR / "results.json")
    p.add_argument("--output-dir", type=Path, default=DEFAULT_DIR)
    args = p.parse_args(argv)
    results = json.loads(args.results.read_text(encoding="utf-8"))
    rows = load_rows(results)
    plot(rows, results["data_status"], args.output_dir / "ablation_comparison.png")
    write_table(rows, results["data_status"], results["canary"],
                args.output_dir / "ablation_comparison_table.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
