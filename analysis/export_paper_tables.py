from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from controltrace.utils.paths import project_root

EXPERIMENTAL = "EXPERIMENTAL_DATA"
DEFAULT_DIR = project_root() / "reports" / "member_2" / "artifacts" / "fixture_smoke_v2"
UNRESOLVABLE = "— (unresolvable)†"
UNDEFINED = "— (undefined)‡"
MARKERS = {"unresolvable": "†", "undefined": "‡", "importance": "§", "ci": "¶"}
MODEL_LABELS = {"logreg": "LR", "random_forest": "RF", "adaption": "Adaption"}
# (metric key, column header, has bootstrap CI)
ABLATION_COLUMNS = (
    ("macro_f1", "Macro-F1", True),
    ("balanced_accuracy", "Bal. acc.", True),
    ("ew_auroc", "EW AUROC", True),
    ("ew_benign_only_auroc", "EW AUROC (benign neg.)", True),
    ("ew_recall_at_zero_fp", "EW recall @0 FP", True),
    ("ew_benign_only_recall_at_zero_fp", "EW recall @0 FP (benign neg.)", True),
    ("ew_recall_at_5pct_fpr", "EW recall @5% FPR", False),
)
IMPORTANCE_CLASS = {"logreg": "mean", "random_forest": "all"}
TOP_K = 10
FOOTNOTES = {
    "unresolvable": "Recall at a target FPR is unresolvable when n_negatives × target < 1: "
                    "no threshold attains that FPR on this test set, so no value is reported.",
    "undefined": "Metric undefined for this split (e.g. a class absent from the pooled test "
                 "predictions); see undefined_metrics in results.json.",
    "importance": "LR: |standardised coefficient| averaged over classes; RF: impurity "
                  "importance. Means ± SD over folds. Family totals are unnormalised sums, so "
                  "they grow with family size and are not comparable across models.",
    "ci": "Brackets: 95% group-bootstrap CI over counterfactual groups (pooled out-of-fold).",
}


def ablation_table(results: dict) -> tuple[list[str], list[list[str]], set[str]]:
    used: set[str] = {"ci"}
    header = ["Ablation", "Model"] + [c[1] for c in ABLATION_COLUMNS]
    details = {(d["ablation"], d["model"]): d for d in results["details"]}
    rows = []
    for rec in results["records"]:
        ablation = rec["experiment_name"].split("::", 1)[1]
        undefined = set(details[(ablation, rec["model_name"])]["undefined_metrics"])
        row = [ablation, MODEL_LABELS.get(rec["model_name"], rec["model_name"])]
        for key, _, has_ci in ABLATION_COLUMNS:
            v = rec["metrics"].get(key)
            if key in undefined or v is None or (isinstance(v, float) and math.isnan(v)):
                tag = "unresolvable" if "fpr" in key and "zero_fp" not in key else "undefined"
                used.add(tag)
                row.append(UNRESOLVABLE if tag == "unresolvable" else UNDEFINED)
                continue
            ci = rec.get("bootstrap_ci_95", {}).get(key) if has_ci else None
            row.append(f"{v:.3f}" + (f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else ""))
        rows.append(row)
    return header, rows, used


def read_importance(path: Path) -> list[dict[str, str]]:
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def top_features(imp: list[dict[str, str]]) -> tuple[list[str], list[list[str]]]:
    header = ["Ablation", "Model", "Rank", "Feature", "Family", "Importance (mean ± SD)"]
    rows = []
    for ablation in dict.fromkeys(r["ablation"] for r in imp):
        for model, cls in IMPORTANCE_CLASS.items():
            sub = [r for r in imp if r["ablation"] == ablation and r["model"] == model
                   and r["class"] == cls and not r["feature"].startswith("__family_total__")]
            sub.sort(key=lambda r: -float(r["importance_mean"]))
            for rank, r in enumerate(sub[:TOP_K], 1):
                rows.append([ablation, MODEL_LABELS[model], str(rank), r["feature"], r["family"],
                             f"{float(r['importance_mean']):.3f} ± "
                             f"{float(r['importance_sd']):.3f}"])
    return header, rows


def family_totals(imp: list[dict[str, str]]) -> tuple[list[str], list[list[str]]]:
    header = ["Ablation", "Model", "Family", "Total importance (mean ± SD)"]
    rows = [[r["ablation"], MODEL_LABELS[r["model"]], r["family"],
             f"{float(r['importance_mean']):.3f} ± {float(r['importance_sd']):.3f}"]
            for r in imp if r["feature"].startswith("__family_total__")
            and r["class"] == IMPORTANCE_CLASS.get(r["model"])]
    return header, rows


def _md_table(header: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(c.replace("|", "\\|") for c in r) + " |" for r in rows]
    return "\n".join(out)


def _tex_escape(s: str) -> str:
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("_", r"\_"),
                 ("#", r"\#"), ("±", r"$\pm$"), ("—", "---"), ("–", "--"), ("×", r"$\times$"),
                 ("<", r"$<$"), ("|", r"$|$"), ("†", r"\textsuperscript{\dag}"),
                 ("‡", r"\textsuperscript{\ddag}"), ("§", r"\S"), ("¶", r"\P"),
                 ("[", "{[}"), ("]", "{]}")):
        s = s.replace(a, b)
    return s


def _tex_table(header: list[str], rows: list[list[str]], caption: str) -> str:
    cols = "l" * len(header)
    body = [r"\begin{table}[t]", r"\centering\scriptsize", rf"\begin{{tabular}}{{{cols}}}",
            r"\hline", " & ".join(_tex_escape(h) for h in header) + r" \\", r"\hline"]
    body += [" & ".join(_tex_escape(c) for c in r) + r" \\" for r in rows]
    body += [r"\hline", r"\end{tabular}", rf"\caption{{{_tex_escape(caption)}}}",
             r"\end{table}"]
    return "\n".join(body)


def render(results: dict, imp: list[dict[str, str]]) -> tuple[str, str]:
    status, canary = results["data_status"], results["canary"]
    a_head, a_rows, used = ablation_table(results)
    t_head, t_rows = top_features(imp)
    f_head, f_rows = family_totals(imp)
    used.add("importance")
    notes = [f"{MARKERS[k]} {FOOTNOTES[k]}" for k in FOOTNOTES if k in used]
    banner = "" if status == EXPERIMENTAL else f"**{status} — these numbers support no findings.**"
    md = "\n\n".join(filter(None, [
        "# ControlTrace paper tables", f"<!-- {canary} -->", f"data_status: `{status}`",
        f"Canary: {canary}", banner,
        "## Table 1. Ablations A–J (pooled out-of-fold, group-disjoint splits) ¶",
        _md_table(a_head, a_rows),
        f"## Table 2. Top-{TOP_K} features (A vs J, raw test folds) §", _md_table(t_head, t_rows),
        "## Table 3. Feature-family totals §", _md_table(f_head, f_rows),
        "## Notes", "\n".join(f"- {n}" for n in notes)])) + "\n"
    tex_banner = "" if status == EXPERIMENTAL else rf"\noindent\textbf{{{_tex_escape(status)}}}"
    tex = "\n\n".join(filter(None, [
        f"% {canary}", f"% data_status: {status}", tex_banner,
        _tex_table(a_head, a_rows, "Ablations A–J. " + FOOTNOTES["ci"]),
        _tex_table(t_head, t_rows, f"Top-{TOP_K} features. " + FOOTNOTES["importance"]),
        _tex_table(f_head, f_rows, "Feature-family totals. " + FOOTNOTES["importance"]),
        r"\par\footnotesize " + r" \\ ".join(_tex_escape(n) for n in notes)])) + "\n"
    return md, tex


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Export the paper tables as Markdown and LaTeX.")
    p.add_argument("--results-dir", type=Path, default=DEFAULT_DIR)
    p.add_argument("--output-dir", type=Path, default=None)
    args = p.parse_args(argv)
    out = args.output_dir or args.results_dir
    results = json.loads((args.results_dir / "results.json").read_text(encoding="utf-8"))
    imp = read_importance(args.results_dir / "feature_importance.csv")
    md, tex = render(results, imp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "paper_tables.md").write_text(md, encoding="utf-8")
    (out / "paper_tables.tex").write_text(tex, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
