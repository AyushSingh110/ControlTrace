from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from controltrace.evaluation.data_status import status_banner  # noqa: E402
from controltrace.evaluation.splits import SPLIT_SCHEMES  # noqa: E402
from controltrace.tracing.io import load_canary  # noqa: E402
from controltrace.utils.paths import project_root  # noqa: E402

DEFAULT_DIR = project_root() / "reports" / "member_2" / "artifacts" / "fixture_smoke_v3"
# Validated default categorical slots 1-2 in fixed order: LR, RF.
MODEL_COLORS = {"logreg": "#257de0", "random_forest": "#f47230"}
MODEL_LABELS = {"logreg": "Logistic regression", "random_forest": "Random forest"}
INK, MUTED, GRID, REF = "#1f1f1f", "#6b6b6b", "#e6e6e6", "#9a9a9a"
THRESHOLD = "train_calibrated_zero_fp"


def read_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _int(v: str) -> int | None:
    return None if v in ("", "None") else int(float(v))


def plot(rows: list[dict], summary: list[dict], data_status: str, path: Path,
         threshold: str = THRESHOLD) -> None:
    rows = [r for r in rows if r["threshold"] == threshold]
    actors = sorted({r["actor_class"] for r in rows if r["binary_label"] == "threat"})
    schemes = [s for s in SPLIT_SCHEMES if any(r["split_scheme"] == s for r in rows)]
    fig, axes = plt.subplots(1, max(len(schemes), 1), figsize=(6.2 * max(len(schemes), 1), 4.6),
                             squeeze=False)
    offsets = {m: (i - 0.5) * 0.28 for i, m in enumerate(MODEL_COLORS)}
    for ax, scheme in zip(axes[0], schemes, strict=False):
        notes, counts = [], {a: [] for a in actors}
        for model, color in MODEL_COLORS.items():
            sub = [r for r in rows if r["split_scheme"] == scheme and r["model"] == model]
            for y, actor in enumerate(actors):
                pts = [_int(r["detection_lead_or_lag_events"]) for r in sub
                       if r["actor_class"] == actor and r["binary_label"] == "threat"]
                hit = [v for v in pts if v is not None]
                ax.plot(hit, [y + offsets[model]] * len(hit), "o", markersize=8, color=color,
                        markeredgecolor="white", markeredgewidth=1.5, alpha=0.9,
                        label=MODEL_LABELS[model] if y == 0 else None)
                if pts:
                    counts[actor].append(f"{'LR' if model == 'logreg' else 'RF'} "
                                         f"{len(hit)}/{len(pts)}")
            s = next((s for s in summary if (s["split_scheme"], s["model"], s["threshold"])
                      == (scheme, model, threshold)), None)
            if s is not None:
                hi = s.get("benign_any_prefix_cp95_high")
                notes.append(f"{MODEL_LABELS[model]}: benign false alarms "
                             f"{s['benign_any_prefix_observed_fp']}/"
                             f"{s['benign_any_prefix_n_benign']}"
                             + ("" if hi is None else f" (CP95 upper {hi:.2f})"))
        ax.axvline(0, color=REF, linewidth=1.2, linestyle="--")
        ax.text(0, -0.75, " adjudicated earliest event", fontsize=7.5, color=MUTED, ha="left")
        ax.set_title(scheme.replace("_", "-"), fontsize=11, color=INK, loc="left")
        ax.set_xlabel("alarm event index − adjudicated earliest event (negative = earlier)",
                      color=MUTED, fontsize=8.5)
        ax.grid(True, axis="x", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#cccccc")
        ax.tick_params(colors=MUTED)
        ax.text(0.0, -0.22, "\n".join(notes), transform=ax.transAxes, fontsize=7.5, color=INK,
                va="top")
        ax.set_yticks(range(len(actors)), [f"type {a}\nalarmed: {' · '.join(counts[a])}"
                                           for a in actors], fontsize=8, color=INK)
        ax.set_ylim(len(actors) - 0.4, -0.9)
    fig.legend(*axes[0][0].get_legend_handles_labels(), frameon=False, fontsize=9, ncol=2,
               loc="upper right", bbox_to_anchor=(0.99, 0.995), labelcolor=INK)
    fig.suptitle("Prefix early warning: first confident alarm vs adjudicated earliest event\n"
                 f"Threshold: {threshold} (training folds only); one dot per alarmed test trace"
                 + status_banner(data_status), fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0.02, 1, 1), w_pad=3)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, metadata={"Description": load_canary()})
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Plot prefix early-warning lead/lag per threat class.")
    p.add_argument("--results-dir", type=Path, default=DEFAULT_DIR)
    p.add_argument("--output-dir", type=Path, default=None)
    args = p.parse_args(argv)
    out = args.output_dir or args.results_dir
    results = json.loads((args.results_dir / "results.json").read_text(encoding="utf-8"))
    rows = read_rows(args.results_dir / "prefix_early_warning.csv")
    plot(rows, results["prefix_early_warning"]["summary"], results["data_status"],
         out / "prefix_early_warning.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
