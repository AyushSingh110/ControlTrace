from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from sklearn.model_selection import GroupKFold

GROUP_HELD_OUT = "group_held_out"
SCENARIO_HELD_OUT = "scenario_held_out"
SPLIT_SCHEMES = (GROUP_HELD_OUT, SCENARIO_HELD_OUT)


class GroupLeakageError(AssertionError):
    pass


def assert_disjoint(train_groups: Sequence[str], test_groups: Sequence[str],
                    what: str = "counterfactual groups") -> None:
    if overlap := set(train_groups) & set(test_groups):
        raise GroupLeakageError(f"{what} in both train and test: {sorted(overlap)}")


def group_kfold(groups: Sequence[str], max_splits: int) -> list[tuple[np.ndarray, np.ndarray]]:
    n = min(max_splits, len(set(groups)))
    if n < 2:
        return []
    idx = np.arange(len(groups))
    folds = list(GroupKFold(n_splits=n).split(idx, groups=list(groups)))
    for tr, te in folds:
        assert_disjoint([groups[i] for i in tr], [groups[i] for i in te])
    return folds


def levels_respect_groups(levels: Sequence[str], groups: Sequence[str]) -> bool:
    seen: dict[str, str] = {}
    for level, group in zip(levels, groups, strict=True):
        if seen.setdefault(group, level) != level:
            return False
    return True


def scenario_kfold(scenarios: Sequence[str], groups: Sequence[str], max_splits: int
                   ) -> list[tuple[np.ndarray, np.ndarray]]:
    # Every trace (and so every group) of a held-out scenario stays out of training.
    if not levels_respect_groups(scenarios, groups):
        raise GroupLeakageError("a counterfactual group spans several scenarios")
    folds = group_kfold(scenarios, max_splits)
    for tr, te in folds:
        assert_disjoint([scenarios[i] for i in tr], [scenarios[i] for i in te], "scenarios")
        assert_disjoint([groups[i] for i in tr], [groups[i] for i in te])
    return folds


def scheme_kfold(scheme: str, scenarios: Sequence[str], groups: Sequence[str],
                 max_splits: int) -> list[tuple[np.ndarray, np.ndarray]]:
    if scheme == GROUP_HELD_OUT:
        return group_kfold(groups, max_splits)
    if scheme == SCENARIO_HELD_OUT:
        return scenario_kfold(scenarios, groups, max_splits)
    raise ValueError(f"unknown split scheme {scheme!r}")


def leave_one_level_out(levels: Sequence[str], groups: Sequence[str]
                        ) -> list[tuple[str, np.ndarray, np.ndarray]]:
    if not levels_respect_groups(levels, groups):
        raise GroupLeakageError("a counterfactual group spans several holdout levels")
    arr = np.asarray(levels)
    out = []
    for level in sorted(set(levels)):
        te = np.flatnonzero(arr == level)
        tr = np.flatnonzero(arr != level)
        assert_disjoint([groups[i] for i in tr], [groups[i] for i in te])
        out.append((level, tr, te))
    return out
