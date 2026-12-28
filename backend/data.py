"""Backend: reading and caching the data files (participants.csv, labels.csv, timelines.csv, raw FreeStep files)."""
from __future__ import annotations

from backend import extractor as F
import contextlib
import io
import numpy as np
import pandas as pd
import re
import streamlit as st
from backend import db
from backend.db import stamp
from config import COHORT_CSV, EXPECTED_MISSING, ROOT


def has_data() -> bool:
    return db.has_table("participants")


def has_labels() -> bool:
    return db.has_table("labels")


@st.cache_data(show_spinner=False)
def _read_cohort(version: float) -> pd.DataFrame | None:
    return db.read_table("participants")


def load_cohort() -> pd.DataFrame | None:
    base = _read_cohort(stamp())
    if base is None:
        return None
    df = base.copy()
    df["sex"] = df["sex"].fillna("Not recorded")
    df["mid_L"] = df["L_midfoot_load_pct"]
    df["mid_R"] = df["R_midfoot_load_pct"]
    df["mid_avg"] = df[["mid_L", "mid_R"]].mean(axis=1)
    df["mid_gap"] = (df["mid_L"] - df["mid_R"]).abs()
    df["needs_review"] = df["flags"].fillna("").apply(lambda f: bool(review_flags(f)))
    return df


@st.cache_data(show_spinner=False)
def _read_labels(version: float) -> pd.DataFrame | None:
    return db.read_table("labels")


def load_labels() -> pd.DataFrame | None:
    base = _read_labels(stamp())
    if base is None:
        return None
    lab = base.copy()
    first = lab.columns[0]
    if "participant_id" not in lab.columns:
        lab = lab.rename(columns={first: "participant_id"})
    return lab


@st.cache_data(show_spinner=False)
def raw_files_index(_stamp: int = 0) -> dict:
    return F.scan_folder(str(ROOT))


def review_flags(flag_text: str) -> list[str]:
    return [x for x in str(flag_text).split(";") if x and x != "nan" and "extra_contact_ignored" not in x]


FLAG_TEXT = [
    ("extra_contact_ignored", "info", "Another footprint was on the plate (probably the other foot stepping on at the end). It was ignored."),
    ("footprint_length_vs_grid_differs", "warn", "FreeStep's foot length and the length measured from the pressure grid disagree."),
    ("zone_area_vs_grid_differs", "warn", "FreeStep's zone areas and the contact area measured from the pressure grid disagree."),
    ("used_right_table_column", "warn", "The result was read from FreeStep's Right table column because it fitted the data better than the Left one."),
    ("under_18_check_eligibility", "warn", "This participant is under 18, outside the approved age range."),
    ("header_identity_differs_between_files", "error", "The three files do not seem to be from the same person (name, birth date, height or weight differ)."),
    ("no_pressure_found", "error", "No pressure was found in this walking file."),
    ("walk_sections_differ", "warn", "The two foot sections inside a walking file are not identical."),
    ("load_not_100pct", "warn", "The load shares do not add up to 100%."),
]


def explain_flags(flag_text: str) -> list[tuple[str, str]]:
    out = []
    for part in str(flag_text).split(";"):
        if not part or part == "nan":
            continue
        where = {"L": "Left walk: ", "R": "Right walk: ", "S": "Standing scan: "}.get(part[:2].rstrip(":"), "")
        key = part[2:] if where else part
        hit = next(((sev, txt) for k, sev, txt in FLAG_TEXT if key.startswith(k)), None)
        if hit:
            out.append((hit[0], where + hit[1]))
        elif re.match(r"^[LRS]_files=", part):
            kind = {"L": "left walking", "R": "right walking", "S": "standing"}[part[0]]
            out.append(("warn", f"Expected exactly one {kind} file, found {part.split('=')[1]}."))
        else:
            out.append(("warn", part))
    return out


def _crop(arr: np.ndarray, margin: int = 2) -> np.ndarray:
    rows, cols = np.where(arr > 0)
    if len(rows) == 0:
        return arr
    r0, r1 = max(rows.min() - margin, 0), rows.max() + margin + 1
    c0, c1 = max(cols.min() - margin, 0), cols.max() + margin + 1
    out = arr[r0:r1, c0:c1].astype(float)
    return 100 * out / out.max()


def build_maps(l_path, r_path, s_path) -> dict:
    maps = {}
    for title, path in (("Left Foot Walking Trial", l_path), ("Right Foot Walking Trial", r_path)):
        if not path:
            continue
        lines, meta, grid, nv = F.read_file(path)
        li = next(i for i, x in enumerate(lines) if x.strip() == "Left foot")
        frames, _, _ = F.parse_frames(lines, li)
        peak = frames.max(axis=0)
        mask, _ = F.foot_blobs(peak, 300)
        maps[title] = _crop(np.where(mask, peak, 0))
    if s_path:
        _, _, grid, _ = F.read_file(s_path)
        maps["Standing Scan (Both Feet)"] = _crop(grid)
    return maps


@st.cache_data(show_spinner="Reading pressure files...")
def build_maps_cached(l_path, r_path, s_path) -> dict:
    return build_maps(l_path, r_path, s_path)


def rebuild_cohort() -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        F.main(str(ROOT), str(COHORT_CSV), EXPECTED_MISSING)
    db.import_csvs(force=True)
    st.cache_data.clear()
    return buf.getvalue()


@st.cache_data(show_spinner=False)
def _read_timelines(version: float) -> pd.DataFrame | None:
    return db.read_table("timelines")


def get_timeline(pid: int) -> pd.DataFrame | None:
    """Pressure over time for one participant: from the database, else straight from the raw files if they are here."""
    tl = _read_timelines(stamp())
    if tl is not None:
        t = tl[tl["participant_id"] == pid]
        if len(t):
            return t
    found = raw_files_index().get(pid, {})
    rows = F.timeline_rows(pid, found) if found else []
    return pd.DataFrame(rows, columns=F.TIMELINE_COLS) if rows else None
