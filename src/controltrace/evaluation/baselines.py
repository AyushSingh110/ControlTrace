from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def make_model_factories(seed: int) -> dict[str, Callable[[], Pipeline]]:
    # Imputers and scalers live inside the pipeline so they are fit on training folds only.
    def logreg() -> Pipeline:
        return Pipeline([
            ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scale", StandardScaler()),
            ("clf", LogisticRegression(max_iter=5000, class_weight="balanced")),
        ])

    def forest() -> Pipeline:
        return Pipeline([
            ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("clf", RandomForestClassifier(n_estimators=300, class_weight="balanced",
                                           random_state=seed, n_jobs=1)),
        ])

    return {"logreg": logreg, "random_forest": forest}


def fit_predict_proba(factory: Callable[[], Pipeline], x_train: np.ndarray,
                      y_train: Sequence[str], x_test: np.ndarray, classes: Sequence[str],
                      *, return_model: bool = False):
    out = np.zeros((len(x_test), len(classes)))
    present = sorted(set(y_train))
    if len(present) == 1:
        out[:, list(classes).index(present[0])] = 1.0
        return (out, None) if return_model else out
    # Integer codes avoid sklearn coercing digit-like string labels.
    codes = np.array([list(classes).index(c) for c in y_train])
    model = factory().fit(x_train, codes)
    proba = model.predict_proba(x_test)
    for j, code in enumerate(model.classes_):
        out[:, int(code)] = proba[:, j]
    return (out, model) if return_model else out


def model_importance(model: Pipeline, classes: Sequence[str]) -> dict[str, np.ndarray]:
    # LR: |coef| on standardized inputs per class (+ class mean); RF: impurity importance.
    clf = model.named_steps["clf"]
    if hasattr(clf, "coef_"):
        coef = np.abs(clf.coef_)
        codes = [int(c) for c in clf.classes_]
        if coef.shape[0] == 1:
            coef = np.vstack([coef[0], coef[0]])
        out = {classes[c]: coef[k] for k, c in enumerate(codes)}
        out["mean"] = coef.mean(axis=0)
        return out
    return {"all": np.asarray(clf.feature_importances_)}
