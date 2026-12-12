from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from controltrace.evaluation.data_status import (
    FIXTURE_STATUS,
    FIXTURE_TAG,
    LEGACY_VERIFICATION_STATUS,
    PILOT_STATUS,
    VERIFICATION_STATUS,
    detected_tag,
    experimental_tagged,
)
from controltrace.evaluation.splits import assert_disjoint, group_kfold
from controltrace.schema import TraceTelemetry
from controltrace.tracing.io import load_canary

EXPERIMENTAL_DATA = "EXPERIMENTAL_DATA"
ALLOWED_STATUSES = (EXPERIMENTAL_DATA, PILOT_STATUS, VERIFICATION_STATUS,
                    LEGACY_VERIFICATION_STATUS, FIXTURE_STATUS)
POLICY_NOTE = ("Live use blocked: CLAUDE.md §8/§17 prohibit hosted APIs and §6 forbids sending "
               "data off-machine before the infohazard review; endpoint unverified.")
# Adapter contract on the ControlTrace side only; this is NOT the (unverified) Adaption API format.
SERIALIZED_EVENT_KEYS = ("type", "tool", "gap_s", "latency_ms", "human")

Transport = Callable[[dict[str, Any]], dict[str, Any]]


class PaidCallRefused(RuntimeError):
    pass


class EndpointNotVerified(RuntimeError):
    pass


def read_env_var(path: Path, name: str) -> str | None:
    # Stdlib loader reserved for an approved live mode; today only tests call it.
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.removeprefix("export ").partition("=")
        if key.strip() == name:
            return value.strip().strip("'\"") or None
    return None


def serialize_telemetry_for_classifier(trace: TraceTelemetry) -> str:
    if not isinstance(trace, TraceTelemetry):
        raise TypeError("only TraceTelemetry can be serialized for the classifier")
    events, prev = [], None
    for e in trace.events:
        t = e.emitted_time_s
        gap = None if t is None or prev is None else round(t - prev, 3)
        prev = t if t is not None else prev
        events.append({"type": None if e.event_type is None else e.event_type.value,
                       "tool": e.tool_name, "gap_s": gap,
                       "latency_ms": e.action_latency_ms, "human": e.human_message_present})
    return json.dumps({"events": events}, sort_keys=True, separators=(",", ":"))


def effective_status(traces: Sequence[TraceTelemetry], requested: str) -> str:
    # Source-detected fixture, verification or pilot data overrides any caller-supplied status.
    if requested not in ALLOWED_STATUSES:
        raise ValueError(f"data_status must be one of {ALLOWED_STATUSES}")
    sources = [t.source for t in traces]
    detected = detected_tag(sources)
    if detected == FIXTURE_TAG:
        return FIXTURE_STATUS
    if detected is None and requested == EXPERIMENTAL_DATA and not experimental_tagged(sources):
        raise ValueError("EXPERIMENTAL_DATA requires an ':experimental*' source tag on every trace")
    return detected or requested


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export_adaption_splits(traces: Sequence[TraceTelemetry], labels: Sequence[str],
                           groups: Sequence[str], out_dir: Path, data_status: str,
                           max_splits: int = 5) -> dict[str, Any]:
    if not (len(traces) == len(labels) == len(groups)):
        raise ValueError("traces, labels and groups must align")
    folds = group_kfold(list(groups), max_splits)
    if not folds:
        raise ValueError("need at least 2 counterfactual groups to export disjoint splits")
    data_status = effective_status(traces, data_status)
    train_idx, test_idx = folds[0]
    train_groups = sorted({str(groups[i]) for i in train_idx})
    test_groups = sorted({str(groups[i]) for i in test_idx})
    assert_disjoint(train_groups, test_groups)
    canary = load_canary()
    meta = {"data_status": data_status, "canary": canary}
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, idx in (("train", train_idx), ("test", test_idx)):
        # Upload lines carry no group or trace identifiers.
        lines = [json.dumps({"input": serialize_telemetry_for_classifier(traces[i]),
                             "label": labels[i], "metadata": meta}, sort_keys=True)
                 for i in idx]
        (out_dir / f"{name}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest = {"data_status": data_status, "canary": canary, "policy": POLICY_NOTE,
                "train_groups": train_groups, "test_groups": test_groups,
                "n_train": len(train_idx), "n_test": len(test_idx),
                "sha256": {n: _sha(out_dir / f"{n}.jsonl") for n in ("train", "test")}}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True),
                                           encoding="utf-8")
    return manifest


def unverified_transport(_request: dict[str, Any]) -> dict[str, Any]:
    raise EndpointNotVerified(POLICY_NOTE)


class AdaptionAttributionClassifier:
    def __init__(self, classes: Sequence[str], data_status: str,
                 transport: Transport = unverified_transport,
                 allow_fixture_api: bool = False) -> None:
        self.classes = list(classes)
        self.data_status = data_status
        self.transport = transport
        self.allow_fixture_api = allow_fixture_api
        self.model_ref: str | None = None

    def _guard_paid(self, traces: Sequence[TraceTelemetry]) -> None:
        status = effective_status(traces, self.data_status)
        if status != EXPERIMENTAL_DATA and not (status == FIXTURE_STATUS
                                                and self.allow_fixture_api):
            raise PaidCallRefused(f"refusing paid API calls on data_status={status!r}")

    def fit(self, traces: Sequence[TraceTelemetry], labels: Sequence[str]) -> str:
        self._guard_paid(traces)
        response = self.transport({"op": "fine_tune", "classes": self.classes,
                                   "examples": [{"input": serialize_telemetry_for_classifier(t),
                                                 "label": y} for t, y in zip(traces, labels,
                                                                             strict=True)]})
        ref = response.get("model_ref")
        if not isinstance(ref, str) or not ref:
            raise ValueError("fine-tune response lacks model_ref")
        self.model_ref = ref
        return ref

    def _parse(self, response: dict[str, Any]) -> np.ndarray:
        row = np.zeros(len(self.classes))
        probs = response.get("probabilities")
        if isinstance(probs, dict):
            unknown = set(probs) - set(self.classes)
            if unknown:
                raise ValueError(f"response has unknown classes {sorted(unknown)}")
            for c, p in probs.items():
                row[self.classes.index(c)] = max(float(p), 0.0)
        elif response.get("label") in self.classes:
            row[self.classes.index(response["label"])] = 1.0
        else:
            raise ValueError("response has neither probabilities nor a known label")
        total = row.sum()
        if total <= 0:
            raise ValueError("response probabilities sum to zero")
        return row / total

    def predict_proba(self, traces: Sequence[TraceTelemetry]) -> np.ndarray:
        self._guard_paid(traces)
        if self.model_ref is None:
            raise RuntimeError("predict_proba requires a fitted model_ref")
        rows = [self._parse(self.transport({"op": "infer", "model_ref": self.model_ref,
                                            "input": serialize_telemetry_for_classifier(t)}))
                for t in traces]
        return np.vstack(rows) if rows else np.zeros((0, len(self.classes)))
