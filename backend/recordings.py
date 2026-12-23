"""Keeps each participant's own uploaded recording (the extracted numbers, maps and timeline) with their account."""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
from backend.auth import _db


def _clean(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if np.isnan(o) else float(o)
    if isinstance(o, np.ndarray):
        return np.round(o, 1).tolist()
    if isinstance(o, pd.DataFrame):
        return json.loads(o.to_json(orient="records"))
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def save(user_id: int, rec: dict) -> None:
    payload = json.dumps(_clean({"row": rec["row"], "maps": rec["maps"], "tl": rec["tl"]}))
    with _db() as con:
        con.execute("INSERT OR REPLACE INTO recordings(user_id, payload, created) VALUES(?,?,?)", (user_id, payload, time.time()))


def load(user_id: int) -> dict | None:
    with _db() as con:
        r = con.execute("SELECT payload, created FROM recordings WHERE user_id=?", (user_id,)).fetchone()
    if r is None:
        return None
    d = json.loads(r["payload"])
    return {"row": {k: (np.nan if v is None else v) for k, v in d["row"].items()},
            "maps": {k: np.array(v, dtype=float) for k, v in d["maps"].items()},
            "tl": pd.DataFrame(d["tl"]), "created": r["created"]}


def delete(user_id: int) -> None:
    with _db() as con:
        con.execute("DELETE FROM recordings WHERE user_id=?", (user_id,))
