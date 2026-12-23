"""Settings shared by the whole app: file locations, thresholds, colours and fixed texts. No logic here."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COHORT_CSV = ROOT / "participants.csv"
LABELS_CSV = ROOT / "labels.csv"
TIMELINES_CSV = ROOT / "timelines.csv"
DB_PATH = Path(os.environ.get("STEPFLOW_DB", ROOT / "stepflow.db"))   # one SQLite file holds everything
MODEL_PATH = ROOT / "models" / "final_model.joblib"
EXPECTED_MISSING = (4, 28)
GAP_POINTS = 8
LEFT_COLOR, RIGHT_COLOR = "#2b6cb0", "#dd6b20"
ZONE_COLORS = {"Front of foot": "#9fb3c8", "Middle of foot (arch)": "#d1495b", "Heel": "#486581"}
FLAT_AI, HIGH_AI = 0.26, 0.21
GRAY = "#9aa5b1"
APP_NAME = "StepFlow"
NAVY = "#0a1a7a"
STAFF_CODE = os.environ.get("STEPFLOW_STAFF_CODE", "STEPFLOW-STAFF")
CLASS_COLORS = {"flat": "#d1495b", "normal": "#2b6cb0", "high": "#dd9f20"}
RECOMMEND = {
    "normal": "Your arch index is in the normal range. Nothing further is suggested from this screening.",
    "flat": "Flat feet are common and often cause no trouble. If you have foot, knee or lower back discomfort, "
            "consider talking to a podiatrist or physiotherapist. Supportive footwear may help.",
    "high": "High arches put more load on the heel and the ball of the foot. If you have discomfort, consider "
            "cushioned footwear and talking to a podiatrist or physiotherapist.",
    "mixed": "Your two feet differ. If you have discomfort on one side, consider talking to a podiatrist or physiotherapist.",
}
DISCLAIMER = "This is a research screening result, not a medical diagnosis."
