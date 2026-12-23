"""Supervised classification: Normal / Unilateral flat / Bilateral flat."""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from scipy.stats import kruskal
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, cohen_kappa_score, confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import GridSearchCV, RepeatedStratifiedKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from config import FLAT_AI

CLASSES = ["Normal", "Unilateral", "Bilateral"]
FOOT = ["forefoot_load_pct", "midfoot_load_pct", "rearfoot_load_pct", "contact_area_cm2", "footprint_length_mm",
        "delta_cof_mm", "global_cof_idx", "stance_ms"]
CONFIGS = {"A": "Arch Index + participant data", "B": "Walking pressure only"}


def three_class(lab: pd.DataFrame) -> pd.Series:
    """Number of flat feet: 0 -> Normal (high arches count as normal), 1 -> Unilateral, 2 -> Bilateral."""
    n = (lab["L_class"] == "flat").astype(int) + (lab["R_class"] == "flat").astype(int)
    return n.map({0: "Normal", 1: "Unilateral", 2: "Bilateral"})


def rule_class(l_ai, r_ai, flat: float = FLAT_AI) -> np.ndarray:
    n = (np.asarray(l_ai) > flat).astype(int) + (np.asarray(r_ai) > flat).astype(int)
    return np.array(["Normal", "Unilateral", "Bilateral"])[n]


def gait_features(coh: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame(index=coh.index)
    for f in FOOT:
        X[f"L_{f}"], X[f"R_{f}"] = coh[f"L_{f}"], coh[f"R_{f}"]
        X[f"asym_{f}"] = (coh[f"L_{f}"] - coh[f"R_{f}"]).abs()   # left-right asymmetry
    X["bmi"], X["age_years"] = coh["bmi"], coh["age_years"]
    return X


def features(coh: pd.DataFrame) -> pd.DataFrame:
    """Config B features (kept under this name for the participant-upload path)."""
    X = gait_features(coh)
    X.insert(0, "participant_id", coh["participant_id"].values)
    return X


def arch_features(d: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame(index=d.index)
    X["L_arch_index"], X["R_arch_index"] = d["L_arch_index"], d["R_arch_index"]
    X["ai_diff"] = (d["L_arch_index"] - d["R_arch_index"]).abs()
    X["ai_max"] = d[["L_arch_index", "R_arch_index"]].max(axis=1)
    X["ai_min"] = d[["L_arch_index", "R_arch_index"]].min(axis=1)
    X["age_years"], X["bmi"] = d["age_years"], d["bmi"]
    X["sex_male"] = (d["sex"] == "Male").astype(float)
    X["sex_unknown"] = d["sex"].isna().astype(float) + (d["sex"] == "Not recorded").astype(float)
    return X


def build_table(coh: pd.DataFrame, lab: pd.DataFrame):
    """One row per participant with everything needed by both configurations, plus the 3-class target."""
    d = coh.merge(lab, on="participant_id")
    y = three_class(d).to_numpy()
    return d, y, {"A": arch_features(d), "B": gait_features(d)}


class KruskalSelect(BaseEstimator, TransformerMixin):
    """Keeps the k features whose values differ most between the classes (Kruskal-Wallis H), computed on the."""

    def __init__(self, k: int | None = 12):
        self.k = k

    def fit(self, X, y):
        X = np.asarray(X, float)
        H = np.zeros(X.shape[1])
        for j in range(X.shape[1]):
            groups = [X[y == c, j] for c in np.unique(y)]
            try:
                H[j] = kruskal(*groups).statistic
            except ValueError:               # all values identical
                H[j] = 0.0
        self.scores_ = np.nan_to_num(H)
        n = X.shape[1] if self.k is None else min(self.k, X.shape[1])
        self.keep_ = np.sort(np.argsort(-self.scores_)[:n])
        return self

    def transform(self, X):
        return np.asarray(X, float)[:, self.keep_]


def make_pipe(name: str, config: str, seed: int = 0):
    steps = [("impute", SimpleImputer(strategy="median"))]
    if config == "B":
        steps.append(("select", KruskalSelect(12)))
    if name in ("Logistic Regression", "SVM (RBF)"):
        steps.append(("scale", StandardScaler()))
    clf = {
        "Logistic Regression": LogisticRegression(max_iter=3000, class_weight="balanced"),
        "Decision Tree": DecisionTreeClassifier(class_weight="balanced", random_state=seed),
        "Random Forest": RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=seed),
        "SVM (RBF)": SVC(class_weight="balanced", probability=True, random_state=seed),
    }[name]
    steps.append(("clf", clf))
    return Pipeline(steps)


def param_grid(name: str, config: str) -> dict:
    g = {
        "Logistic Regression": {"clf__C": [0.1, 1, 10]},
        "Decision Tree": {"clf__max_depth": [2, 3, 4, 5], "clf__min_samples_leaf": [1, 3]},
        "Random Forest": {"clf__max_depth": [3, 5, None], "clf__min_samples_leaf": [1, 3]},
        "SVM (RBF)": {"clf__C": [0.1, 1, 10], "clf__gamma": ["scale", 0.01, 0.1]},
    }[name]
    if config == "B":
        g = {**g, "select__k": [8, 12, 20]}
    return g


MODELS = ["Logistic Regression", "Decision Tree", "Random Forest", "SVM (RBF)"]


def _specificity(cm: np.ndarray) -> float:
    out = []
    for i in range(cm.shape[0]):
        tn = cm.sum() - cm[i].sum() - cm[:, i].sum() + cm[i, i]
        fp = cm[:, i].sum() - cm[i, i]
        out.append(tn / (tn + fp) if tn + fp else np.nan)
    return float(np.nanmean(out))


def evaluate_config(X: pd.DataFrame, y: np.ndarray, config: str, folds: int = 5, repeats: int = 5, seed: int = 0,
                    inner: int = 3, n_jobs: int = 2, log=print) -> dict:
    """Nested cross-validation. Outer: participant-wise stratified k-fold repeated `repeats` times."""
    Xn = X.to_numpy(float)
    outer = RepeatedStratifiedKFold(n_splits=folds, n_repeats=repeats, random_state=seed)
    out = {}
    for name in MODELS:
        rows, params = [], []
        cm_sum = np.zeros((3, 3))
        per_class = []
        correct = np.zeros(len(y)); seen = np.zeros(len(y))
        for tr, te in outer.split(Xn, y):
            gs = GridSearchCV(make_pipe(name, config, seed), param_grid(name, config), scoring="f1_macro",
                              cv=StratifiedKFold(inner, shuffle=True, random_state=seed), n_jobs=n_jobs, refit=True)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                gs.fit(Xn[tr], y[tr])
            p = gs.predict(Xn[te]); pr = gs.predict_proba(Xn[te])
            params.append(tuple(sorted(gs.best_params_.items(), key=lambda kv: kv[0])))
            cm = confusion_matrix(y[te], p, labels=CLASSES)
            cm_sum += cm
            try:
                auc = roc_auc_score(y[te], pr, multi_class="ovr", average="macro", labels=list(gs.classes_))   # classes_ are sorted
            except ValueError:
                auc = np.nan
            rows.append(dict(
                accuracy=accuracy_score(y[te], p),
                precision=precision_score(y[te], p, average="macro", labels=CLASSES, zero_division=0),
                recall=recall_score(y[te], p, average="macro", labels=CLASSES, zero_division=0),
                f1=f1_score(y[te], p, average="macro", labels=CLASSES, zero_division=0),
                specificity=_specificity(cm), kappa=cohen_kappa_score(y[te], p, labels=CLASSES), auc=auc))
            per_class.append([precision_score(y[te], p, labels=CLASSES, average=None, zero_division=0),
                              recall_score(y[te], p, labels=CLASSES, average=None, zero_division=0),
                              f1_score(y[te], p, labels=CLASSES, average=None, zero_division=0)])
            correct[te] += (p == y[te]); seen[te] += 1
        df = pd.DataFrame(rows)
        pc = np.mean(per_class, axis=0)            # 3 (P,R,F1) x 3 (classes)
        mode = max(set(params), key=params.count)
        out[name] = dict(
            mean=df.mean().to_dict(), sd=df.std(ddof=0).to_dict(),
            per_class={c: dict(precision=float(pc[0][i]), recall=float(pc[1][i]), f1=float(pc[2][i])) for i, c in enumerate(CLASSES)},
            confusion=(cm_sum / repeats).tolist(),
            best_params={k: (v if not isinstance(v, (np.integer, np.floating)) else v.item()) for k, v in mode},
            participant_correct=(correct / np.maximum(seen, 1)).tolist())
        log(f"  config {config}  {name:20s} acc {df.accuracy.mean():.3f}  macro-F1 {df.f1.mean():.3f}")
    return out


def fit_final(coh: pd.DataFrame, lab: pd.DataFrame, config: str = "B", model: str = "Random Forest", params: dict | None = None,
              seed: int = 0):
    """Trains the chosen model on every labelled participant (parameters chosen by cross-validation)."""
    d, y, X = build_table(coh, lab)
    pipe = make_pipe(model, config, seed)
    if params:
        pipe.set_params(**params)
    pipe.fit(X[config].to_numpy(float), y)
    return {"pipe": pipe, "config": config, "model": model, "columns": list(X[config].columns), "gait_cols": list(coh.columns)}


def predict_person(bundle, row: dict) -> dict[str, float]:
    """Probability of Normal / Unilateral / Bilateral for one extracted walking recording (Config B)."""
    df = pd.DataFrame([row]).reindex(columns=bundle["gait_cols"])
    X = gait_features(df).reindex(columns=bundle["columns"]).to_numpy(float)
    p = bundle["pipe"].predict_proba(X)[0]
    return {c: float(v) for c, v in zip(bundle["pipe"].classes_, p)}
