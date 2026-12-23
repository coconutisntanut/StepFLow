"""The database: one SQLite file (stepflow.db) holds everything."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager

import pandas as pd

from config import COHORT_CSV, DB_PATH, LABELS_CSV, TIMELINES_CSV


@contextmanager
def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def has_table(name: str) -> bool:
    with connect() as con:
        return con.execute("SELECT 1 FROM sqlite_master WHERE name=? AND type IN ('table','view')", (name,)).fetchone() is not None


def stamp() -> float:
    """Changes whenever the research data change (not on logins). Used as a cache key."""
    if not has_table("meta"):
        return 0.0
    with connect() as con:
        r = con.execute("SELECT value FROM meta WHERE key='data_version'").fetchone()
    return float(r["value"]) if r else 0.0


def _bump(con) -> None:
    import time
    con.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('data_version', ?)", (str(time.time()),))


def read_table(name: str) -> pd.DataFrame | None:
    if not has_table(name):
        return None
    with connect() as con:
        return pd.read_sql_query(f"SELECT * FROM {name}", con)


def write_table(name: str, df: pd.DataFrame) -> None:
    with connect() as con:
        df.to_sql(name, con, if_exists="replace", index=False)
        if name in ("participants", "labels", "timelines"):
            col = "participant_id"
            con.execute(f"CREATE INDEX IF NOT EXISTS ix_{name}_pid ON {name}({col})")
            _bump(con)


def _make_view() -> None:
    """A tidy one-row-per-foot view of Fair's wide label table, handy for SQL queries and for the report."""
    with connect() as con:
        con.execute("DROP VIEW IF EXISTS feet")
        con.execute("""CREATE VIEW feet AS
            SELECT participant_id, 'L' AS side, L_arch_index AS arch_index, L_class AS class, L_borderline AS borderline,
                   L_cut_toward_heel AS ai_cut_heel, L_cut_toward_toes AS ai_cut_toes, L_file AS source_file FROM labels
            UNION ALL
            SELECT participant_id, 'R', R_arch_index, R_class, R_borderline, R_cut_toward_heel, R_cut_toward_toes, R_file FROM labels""")


def import_csvs(force: bool = False) -> list[str]:
    """Loads participants.csv, labels.csv and timelines.csv into the database. Only fills what is missing unless force."""
    done = []
    for name, path in (("participants", COHORT_CSV), ("labels", LABELS_CSV), ("timelines", TIMELINES_CSV)):
        if path.exists() and (force or not has_table(name)):
            df = pd.read_csv(path)
            if name == "labels" and "participant_id" not in df.columns:
                df = df.rename(columns={df.columns[0]: "participant_id"})
            write_table(name, df)
            done.append(f"{name}: {len(df)} rows")
    if has_table("labels"):
        _make_view()
    return done


def ensure_ready() -> None:
    """Called once when the app starts: creates the research tables from the CSV exports the first time."""
    if not (has_table("participants") and has_table("labels")):
        import_csvs()


def replace_participant(row: dict, timeline: pd.DataFrame | None = None) -> int:
    """Adds one participant (or replaces the same ID) in participants, and in timelines if given. Returns the new count."""
    pid = int(row["participant_id"])
    new = pd.DataFrame([row])
    old = read_table("participants")
    if old is None:
        out = new
    else:
        out = pd.concat([old[old["participant_id"] != pid], new], ignore_index=True)
        cols = list(old.columns) + [c for c in out.columns if c not in old.columns]
        out = out[cols]
    out = out.sort_values("participant_id")
    write_table("participants", out)
    if timeline is not None and len(timeline):
        old_tl = read_table("timelines")
        tl = timeline if old_tl is None else pd.concat([old_tl[old_tl["participant_id"] != pid], timeline], ignore_index=True)
        write_table("timelines", tl)
    return len(out)


def export_csv(name: str) -> bytes:
    df = read_table(name)
    return (df if df is not None else pd.DataFrame()).to_csv(index=False).encode()


def save_evaluation(result: dict) -> None:
    with connect() as con:
        con.execute("CREATE TABLE IF NOT EXISTS evaluations (id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL, payload TEXT NOT NULL)")
        import time
        con.execute("INSERT INTO evaluations(created, payload) VALUES(?,?)", (time.time(), json.dumps(result)))


def load_evaluation() -> dict | None:
    if not has_table("evaluations"):
        return None
    with connect() as con:
        r = con.execute("SELECT payload FROM evaluations ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(r["payload"]) if r else None
