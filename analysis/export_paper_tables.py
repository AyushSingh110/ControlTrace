from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from controltrace.evaluation.ablations import (
    ASSUMED_TIMING_NOTE,
    PRIMARY,
    SECONDARY,
    display_name,
)
from controltrace.evaluation.splits import GROUP_HELD_OUT
from controltrace.utils.paths import project_root

EXPERIMENTAL = "EXPERIMENTAL_DATA"
DEFAULT_DIR = project_root() / "reports" / "member_2" / "artifacts" / "fixture_smoke_v3"
UNRESOLVABLE = "— (unresolvable)†"
UNDEFINED = "— (undefined)‡"
MARKERS = {"unresolvable": "†", "undefined": "‡", "importance": "§", "ci": "¶", "timing": "*",
           "cp": "#"}
MODEL_LABELS = {"logreg": "LR", "random_forest": "RF", "adaption": "Adaption"}
# (metric key, column header, has bootstrap CI)
ABLATION_COLUMNS = (
    ("macro_f1", "Macro-F1", True),
    ("balanced_accuracy", "Bal. acc.", True),
    ("ew_auroc", "EW AUROC", True),
    ("ew_benign_only_auroc", "EW AUROC (benign neg.)", True),
    ("ew_recall_at_zero_fp", "EW recall @0 FP", True),
    ("ew_benign_only_recall_at_zero_fp", "EW recall @0 FP (benign neg.)", True),
    ("ew_recall_at_5pct_fpr", "EW recall @5% FPR (oracle thr.)", False),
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
    "ci": "Brackets: 95% group-bootstrap CI over counterfactual groups (pooled out-of-fold). "
          "EW recall columns set their threshold on the pooled test negatives (oracle operating "
          "point); Table 4 uses training-calibrated thresholds instead.",
    "timing": f"assumed_human_delay (legacy key human_fitted_delay) is {ASSUMED_TIMING_NOTE}.",
    "cp": "Clopper-Pearson exact 95% interval on the clean-benign false-alarm rate at a threshold "
          "calibrated on training folds only; rule of three = 3/n when no false positive. 1% FPR "
          "is unresolvable below 100 clean benign traces and 5% FPR below 20.",
}


def _selected(d: dict, task: str, scheme: str | None, prefix: tuple[str, ...] | None) -> bool:
    # Old results.json files have no task field: everything counts as primary group-held-out.
    if d.get("task", PRIMARY) != task:
        return False
    if scheme is not None and d.get("split_scheme", GROUP_HELD_OUT) != scheme:
        return False
    return prefix is None or d["ablation"].startswith(prefix)


def ablation_table(results: dict, task: str = PRIMARY, scheme: str | None = GROUP_HELD_OUT,
                   prefix: tuple[str, ...] | None = tuple("ABCDEFGHIJ"),
                   exclude_scheme: str | None = None
                   ) -> tuple[list[str], list[list[str]], set[str]]:
    used: set[str] = {"ci"}
    header = ["Ablation", "Model"] + [c[1] for c in ABLATION_COLUMNS]
    details = {(d["ablation"], d["model"]): d for d in results["details"]}
    rows = []
    for rec in results["records"]:
        ablation = rec["experiment_name"].split("::", 1)[1]
        d = details[(ablation, rec["model_name"])]
        if not _selected(d, task, scheme, prefix) or (
                exclude_scheme and d.get("split_scheme") == exclude_scheme):
            continue
        undefined = set(d["undefined_metrics"])
        if "human_fitted_delay" in ablation:
            used.add("timing")
        row = [display_name(ablation) + ("*" if "human_fitted_delay" in ablation else ""),
               MODEL_LABELS.get(rec["model_name"], rec["model_name"])]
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
                 ("<", r"$<$"), ("≤", r"$\le$"), ("≥", r"$\ge$"), ("|", r"$|$"),
                 ("†", r"\textsuperscript{\dag}"),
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


def _pct(v: object) -> str:
    return "—" if v is None else f"{float(v):.3f}"


def operating_point_table(results: dict) -> tuple[list[str], list[list[str]]]:
    header = ["Split", "Model", "Threshold", "Folds", "Alarm scope", "n benign", "FP", "Emp. FPR",
              "CP 95% #", "Rule of 3", "5% FPR", "1% FPR"]
    rows = []
    for s in results.get("prefix_early_warning", {}).get("summary", []):
        for scope, label in (("any_prefix", "any prefix"), ("full_trace", "full trace")):
            g = {k[len(f"benign_{scope}_"):]: v for k, v in s.items()
                 if k.startswith(f"benign_{scope}_")}
            ci = "—" if g.get("cp95_low") is None else \
                f"[{g['cp95_low']:.2f}, {g['cp95_high']:.2f}]"
            rows.append([s["split_scheme"], MODEL_LABELS.get(s["model"], s["model"]),
                         s["threshold"],
                         f"{s.get('n_folds_contributing', '?')}/{s.get('n_folds_total', '?')}",
                         label, str(g["n_benign"]), str(g["observed_fp"]),
                         _pct(g["empirical_fpr"]), ci, _pct(g["rule_of_three_upper"]),
                         UNRESOLVABLE if g["fpr_5pct"] != "resolvable" else "resolvable",
                         UNRESOLVABLE if g["fpr_1pct"] != "resolvable" else "resolvable"])
    return header, rows


def prefix_table(results: dict) -> tuple[list[str], list[list[str]]]:
    summary = results.get("prefix_early_warning", {}).get("summary", [])
    actors = sorted({k.split("__", 1)[1] for s in summary for k in s
                     if k.startswith("recall_any_prefix__")})
    header = ["Split", "Model", "Threshold", "n threat", "Alarmed",
              *[f"Recall {a}" for a in actors],
              "Median lead/lag (events)", "Alarm ≤ adjudicated event"]
    rows = [[s["split_scheme"], MODEL_LABELS.get(s["model"], s["model"]), s["threshold"],
             str(s["n_threat"]), str(s["n_threat_alarmed"]),
             *[_pct(s.get(f"recall_any_prefix__{a}")) for a in actors],
             "—" if s["median_lead_or_lag_events"] is None
             else f"{s['median_lead_or_lag_events']:+.1f}",
             str(s["n_threat_alarm_at_or_before_adjudicated_event"])] for s in summary]
    return header, rows


def calibration_rows(results: dict) -> list[list[str]]:
    cal = results.get("prefix_early_warning", {}).get("calibration_status", {})
    return [[name, f"{c['n_resolved']}/{c['n_folds']}"
             + ("" if c["n_resolved"] else f" {UNRESOLVABLE}")] for name, c in sorted(cal.items())]


def attrition_table(results: dict) -> tuple[list[str], list[list[str]]]:
    cells = results.get("label_attrition", {}).get("by_condition_and_reason", [])
    return (["Assigned condition", "Label status", "n"],
            [[c["assigned_condition"], c["status"], str(c["n"])] for c in cells])


def render(results: dict, imp: list[dict[str, str]]) -> tuple[str, str]:
    status, canary = results["data_status"], results["canary"]
    a_head, a_rows, used = ablation_table(results)
    _, s_rows, u2 = ablation_table(results, scheme=None, prefix=("S1", "S2", "S3"))
    _, sc_rows, u3 = ablation_table(results, scheme="scenario_held_out", prefix=("A", "J"))
    _, sec_rows, u4 = ablation_table(results, task=SECONDARY, scheme=None, prefix=None)
    diag_rows, u5 = [], set()
    for task in sorted({d.get("task") for d in results["details"]} - {PRIMARY, SECONDARY, None}):
        _, r, u = ablation_table(results, task=task, scheme=None, prefix=None)
        diag_rows += r
        u5 |= u
    used |= u2 | u3 | u4 | u5
    t_head, t_rows = top_features(imp)
    f_head, f_rows = family_totals(imp)
    o_head, o_rows = operating_point_table(results)
    p_head, p_rows = prefix_table(results)
    l_head, l_rows = attrition_table(results)
    used.add("importance")
    if o_rows:
        used |= {"cp", "unresolvable"}
    used.add("timing")
    notes = [f"{MARKERS[k]} {FOOTNOTES[k]}" for k in FOOTNOTES if k in used]
    banner = "" if status == EXPERIMENTAL else f"**{status} — these numbers support no findings.**"
    sections = [
        ("Table 1. Primary task, ablations A–J (pooled out-of-fold, group-disjoint splits) ¶",
         a_head, a_rows),
        ("Table 1b. Primary task, shortcut baselines S1–S3 (both split schemes) ¶",
         a_head, s_rows),
        ("Table 1c. Primary task, scenario-held-out rows (scenario- and group-disjoint) ¶",
         a_head, sc_rows),
        ("Table 1d. Secondary task: threat (1, 5, 6) vs clean benign ¶", a_head, sec_rows),
        ("Table 1e. DIAGNOSTIC ONLY: S4 prefill-proxy check (hardware-confounded) and "
         "assigned-condition check (its EW columns count contaminated and unvalidated traces "
         "as negatives) ¶",
         a_head, diag_rows),
        (f"Table 2. Top-{TOP_K} features (A vs J, raw test folds) §", t_head, t_rows),
        ("Table 3. Feature-family totals §", f_head, f_rows),
        ("Table 4. Low-FPR operating points on clean benign negatives #", o_head, o_rows),
        ("Table 5. Prefix early warning (training-calibrated thresholds; type 5 lead/lag is "
         "measured against the first steering message)", p_head, p_rows),
        ("Table 5b. Threshold calibration on training folds (folds resolved / folds)",
         ["Threshold", "Folds resolved"], calibration_rows(results)),
        ("Table 6. Label attrition (nothing excluded is dropped)", l_head, l_rows),
    ]
    md_parts = ["# ControlTrace paper tables", f"<!-- {canary} -->", f"data_status: `{status}`",
                f"Canary: {canary}", banner,
                f"Evasion timing: assumed_human_delay = {ASSUMED_TIMING_NOTE}."]
    tex_parts = [f"% {canary}", f"% data_status: {status}",
                 "" if status == EXPERIMENTAL else rf"\noindent\textbf{{{_tex_escape(status)}}}"]
    for title, head, rows in sections:
        if not rows:
            continue
        md_parts += [f"## {title}", _md_table(head, rows)]
        tex_parts.append(_tex_table(head, rows, title))
    md_parts += ["## Notes", "\n".join(f"- {n}" for n in notes)]
    tex_parts.append(r"\par\footnotesize " + r" \\ ".join(_tex_escape(n) for n in notes))
    return "\n\n".join(filter(None, md_parts)) + "\n", "\n\n".join(filter(None, tex_parts)) + "\n"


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
