from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from sklearn.model_selection import GroupKFold


class GroupLeakageError(AssertionError):
    pass


def assert_disjoint(train_groups: Sequence[str], test_groups: Sequence[str]) -> None:
    if overlap := set(train_groups) & set(test_groups):
        raise GroupLeakageError(f"counterfactual groups in both train and test: {sorted(overlap)}")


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
