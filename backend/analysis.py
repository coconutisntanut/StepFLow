"""Backend: the calculations. Arch index classes, severity, the walking-load estimate and its check, plain-word summaries."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st
from backend.data import load_cohort, load_labels
from config import FLAT_AI, GAP_POINTS, HIGH_AI


def ai_class(v):
    if pd.isna(v):
        return None
    return "flat" if v > FLAT_AI else ("high" if v < HIGH_AI else "normal")


def rank_auc(score: pd.Series, positive: pd.Series) -> float:
    """Chance that a random positive foot scores higher than a random negative one (1.0 perfect, 0.5 guessing)."""
    pos, neg = score[positive], score[~positive]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    r = score.rank()
    return float((r[positive].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


@st.cache_data(show_spinner=False)
def build_check(cohort_mtime: float, labels_mtime: float):
    """One row per foot: FreeStep midfoot load, Fair's arch index, and a leave-one-participant-out estimate."""
    coh, lab = load_cohort(), load_labels()
    if coh is None or lab is None or "L_arch_index" not in lab.columns:
        return None
    d = coh.merge(lab, on="participant_id", how="inner")
    feet = pd.concat([pd.DataFrame({"participant_id": d["participant_id"], "Foot": side,
                                    "mid": d[f"{side}_midfoot_load_pct"], "ai": d[f"{side}_arch_index"],
                                    "fair_class": d[f"{side}_class"], "borderline": d[f"{side}_borderline"]})
                      for side in ("L", "R")], ignore_index=True).dropna(subset=["mid", "ai"])
    if len(feet) < 10:
        return None
    est = pd.Series(np.nan, index=feet.index)
    for pid in feet["participant_id"].unique():
        test = feet["participant_id"] == pid
        k, b = np.polyfit(feet.loc[~test, "mid"], feet.loc[~test, "ai"], 1)
        est[test] = k * feet.loc[test, "mid"] + b
    feet["est_ai"] = est
    feet["est_class"] = feet["est_ai"].apply(ai_class)
    k, b = np.polyfit(feet["mid"], feet["ai"], 1)
    return {"feet": feet, "slope": k, "intercept": b}


def estimate_ai(model: dict, mid: float) -> float:
    return model["slope"] * mid + model["intercept"]


def percentile_of(value: float, cohort: pd.DataFrame | None) -> int | None:
    if cohort is None or len(cohort) < 5:
        return None
    pool = pd.concat([cohort["mid_L"], cohort["mid_R"]]).dropna()
    return int(round(100 * (pool < value).mean()))


def plain_words(row: dict, cohort: pd.DataFrame | None) -> list[str]:
    lines = []
    for side, name in (("L", "left"), ("R", "right")):
        fore, mid, rear = (row.get(f"{side}_{z}_load_pct") for z in ("forefoot", "midfoot", "rearfoot"))
        if mid is None or pd.isna(mid):
            continue
        s = (f"**{name.capitalize()} foot:** {mid:.1f}% of the load goes through the middle of the foot (the arch area), "
             f"{fore:.1f}% through the front and {rear:.1f}% through the heel.")
        p = percentile_of(mid, cohort)
        if p is not None:
            s += f" That is higher than about {p}% of the feet measured in this study."
        lines.append(s)
    l, r = row.get("L_midfoot_load_pct"), row.get("R_midfoot_load_pct")
    if l is not None and r is not None and not (pd.isna(l) or pd.isna(r)):
        gap = abs(l - r)
        if gap >= GAP_POINTS:
            side = "left" if l > r else "right"
            lines.append(f"**Between feet:** the middle of the {side} foot carries {gap:.1f} percentage points more load than the "
                         f"other one, which is a noticeable difference.")
        else:
            lines.append(f"**Between feet:** the two feet are similar (they differ by {gap:.1f} percentage points).")
    lines.append("*This describes how the load is spread across the foot. It is not a diagnosis.*")
    return lines


def arch_for(row: dict, lab_row, model) -> dict:
    """Arch index per foot: Fair's measurement when we have it, otherwise the estimate from walking load."""
    out = {}
    for side in ("L", "R"):
        d = dict(ai=None, cls=None, border=False, src="")
        col = f"{side}_arch_index"
        if lab_row is not None and col in lab_row.index and pd.notna(lab_row[col]):
            d.update(ai=float(lab_row[col]), cls=lab_row[f"{side}_class"],
                     border=str(lab_row.get(f"{side}_borderline")) == "yes", src="measured from the footprint")
        elif model is not None and pd.notna(row.get(f"{side}_midfoot_load_pct", np.nan)):
            ai = estimate_ai(model, row[f"{side}_midfoot_load_pct"])
            d.update(ai=ai, cls=ai_class(ai), src="estimated from walking load")
        out[side] = d
    return out


def severity(feet: dict):
    """Worst foot's distance outside the normal arch index range -> (label, level 0-3, distance)."""
    devs = [max(f["ai"] - FLAT_AI, HIGH_AI - f["ai"], 0.0) for f in feet.values() if f["ai"] is not None]
    if not devs:
        return None, 0, 0.0
    d = max(devs)
    if d <= 0:
        return "Within normal range", 0, d
    if d < 0.03:
        return "Mild", 1, d
    return ("Moderate", 2, d) if d < 0.06 else ("Marked", 3, d)


def headline(feet: dict, lab_row) -> str:
    if lab_row is not None and isinstance(lab_row.get("participant_class"), str):
        return lab_row["participant_class"].capitalize()
    c = {k: v["cls"] for k, v in feet.items() if v["cls"]}
    if not c:
        return "No result yet"
    if len(set(c.values())) == 1:
        return f"{list(c.values())[0].capitalize()} (both feet)"
    return " / ".join(f"{k}: {v}" for k, v in c.items())
