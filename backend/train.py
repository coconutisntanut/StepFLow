"""Trains and evaluates everything, saves the results to the database and the final model to models/."""
from __future__ import annotations

import argparse
import time

import joblib
import numpy as np
import pandas as pd

from backend import db
from backend.model import (CLASSES, CONFIGS, build_table, evaluate_config, fit_final, rule_class)
from config import MODEL_PATH


def label_stability(lab: pd.DataFrame) -> dict:
    """How many participants keep their class when Fair's toe cut moves about 8 mm towards the heel or the toes."""
    base = rule_class(lab["L_arch_index"], lab["R_arch_index"])
    out = {}
    for k, (l, r) in {"toward_heel": ("L_cut_toward_heel", "R_cut_toward_heel"), "toward_toes": ("L_cut_toward_toes", "R_cut_toward_toes")}.items():
        out[k] = float((rule_class(lab[l], lab[r]) == base).mean())
    feet = pd.concat([lab[["L_arch_index", "L_class", "L_cut_toward_heel", "L_cut_toward_toes"]].set_axis(["ai", "cls", "h", "t"], axis=1),
                      lab[["R_arch_index", "R_class", "R_cut_toward_heel", "R_cut_toward_toes"]].set_axis(["ai", "cls", "h", "t"], axis=1)])
    cls = lambda v: np.where(v > 0.26, "flat", np.where(v < 0.21, "high", "normal"))
    out["feet_stable"] = float(((cls(feet.h) == feet.cls) & (cls(feet.t) == feet.cls)).mean())
    out["feet_borderline"] = int(((cls(feet.h) != feet.cls) | (cls(feet.t) != feet.cls)).sum())
    return out


def run(repeats: int = 5, log=print) -> dict:
    db.ensure_ready()
    coh, lab = db.read_table("participants"), db.read_table("labels")
    d, y, X = build_table(coh, lab)
    t0 = time.time()
    res = {"n_participants": int(len(d)), "n_feet": int(2 * len(d)), "class_counts": {c: int((y == c).sum()) for c in CLASSES},
           "folds": 5, "repeats": repeats, "inner_folds": 3, "configs": {}, "stability": label_stability(lab),
           "features": {k: list(v.columns) for k, v in X.items()},
           "rule_baseline": {"accuracy": float((rule_class(d["L_arch_index"], d["R_arch_index"]) == y).mean())},
           "majority_baseline": float(pd.Series(y).value_counts(normalize=True).max())}
    for cfg in ("A", "B"):
        log(f"Config {cfg}: {CONFIGS[cfg]}")
        res["configs"][cfg] = evaluate_config(X[cfg], y, cfg, repeats=repeats, log=log)
    best_b = max(res["configs"]["B"], key=lambda m: res["configs"]["B"][m]["mean"]["f1"])
    pc = np.array(res["configs"]["B"][best_b]["participant_correct"])
    bd = (d["any_borderline"] == "yes").to_numpy()
    res["borderline_split"] = {"model": best_b, "stable_acc": float(pc[~bd].mean()), "borderline_acc": float(pc[bd].mean()),
                               "n_stable": int((~bd).sum()), "n_borderline": int(bd.sum())}
    res["best"] = {cfg: max(res["configs"][cfg], key=lambda m: res["configs"][cfg][m]["mean"]["f1"]) for cfg in ("A", "B")}
    res["seconds"] = round(time.time() - t0)
    m = res["best"]["B"]
    bundle = fit_final(coh, lab, "B", m, res["configs"]["B"][m]["best_params"])
    MODEL_PATH.parent.mkdir(exist_ok=True)
    joblib.dump(bundle, MODEL_PATH)
    res["final_model"] = {"config": "B", "model": m, "params": res["configs"]["B"][m]["best_params"]}
    db.save_evaluation(res)
    log(f"done in {res['seconds']} s; final model {m} saved to {MODEL_PATH}")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    run(repeats=2 if a.quick else 5)
