"""Reads one person's three FreeStep files (left walk, right walk, standing scan) and works out their numbers."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd
from backend import extractor as F
from backend.data import build_maps


def read_recording(files) -> tuple[dict | None, list[str]]:
    """files: Streamlit uploads. Returns ({row, maps, tl}, []) or (None, [problems in plain words])."""
    parsed, problems = {}, []
    for f in files:
        m = F.FNAME.match(f.name)
        if not m:
            problems.append(f"'{f.name}' does not look like a FreeStep file (expected names like 10_L_T7.csv, 10_R_T8.csv, 10_Static.csv).")
            continue
        kind = "S" if m.group(4) else m.group(2).upper()
        parsed.setdefault(kind, []).append((int(m.group(1)), f))
    ids = {pid for lst in parsed.values() for pid, _ in lst}
    if len(ids) > 1:
        problems.append("These files seem to belong to different people. Upload the three files of one person.")
    for kind, name in (("L", "left walk"), ("R", "right walk"), ("S", "standing scan")):
        n = len(parsed.get(kind, []))
        if n != 1:
            problems.append(f"Need exactly one {name} file, found {n}.")
    if problems:
        return None, problems
    pid = ids.pop()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            paths = {}
            for kind, lst in parsed.items():
                _, f = lst[0]
                p = Path(tmp) / f.name
                p.write_bytes(f.getvalue())
                paths[kind] = [str(p)]
            row = F.participant_row(pid, paths)
            tl = pd.DataFrame(F.timeline_rows(pid, paths), columns=F.TIMELINE_COLS)
            maps = build_maps(paths["L"][0], paths["R"][0], paths["S"][0])
    except Exception as e:
        return None, [f"Could not read these files ({type(e).__name__}). Please check they are the original FreeStep exports."]
    return {"row": row, "maps": maps, "tl": tl}, []
