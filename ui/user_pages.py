"""Design: the page a participant sees."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from backend.analysis import arch_for, build_check, headline, severity
from backend.data import get_timeline, load_cohort, load_labels
from backend.data import has_data, has_labels, stamp
from config import CLASS_COLORS, DISCLAIMER, FLAT_AI, GAP_POINTS, HIGH_AI, LEFT_COLOR, MODEL_PATH, RECOMMEND, RIGHT_COLOR
from backend import auth, ingest, recordings
from backend.model import fit_final, predict_person
from backend.analysis import plain_words
from backend.data import explain_flags
from ui.components import load_split_chart, show_maps
from ui.auth_pages import current_user, require_role
from ui.components import card_title, severity_donut, timeline_chart


def _linked_view(pid: int):
    """A participant an admin has linked to the cohort: shows the arch-index result from the cohort files."""
    coh, lab = load_cohort(), load_labels()
    if coh is None or pid not in coh["participant_id"].astype(int).tolist():
        st.info("Your linked result is not ready yet. You can upload your own recording below.")
        return
    row = coh[coh["participant_id"] == pid].iloc[0].to_dict()
    lab_row = None
    if lab is not None and len(lab[lab["participant_id"] == pid]):
        lab_row = lab[lab["participant_id"] == pid].iloc[0]
    chk = build_check(stamp(), stamp()) if has_labels() else None
    feet = arch_for(row, lab_row, chk)
    sev_label, sev_level, sev_d = severity(feet)
    st.caption(f"Participant {pid} · examined {row.get('exam_date', 'n/a')}")

    a, b = st.columns([1, 2.2])
    with a.container(border=True, height=340):
        card_title("Your result")
        st.markdown(f"<div class='big-result'>{headline(feet, lab_row)}</div>", unsafe_allow_html=True)
        for side, name in (("L", "Left foot"), ("R", "Right foot")):
            f = feet[side]
            if f["ai"] is not None:
                st.markdown(f"**{name}:** {f['cls']}  \n arch index {f['ai']:.3f}")
                if f["border"]:
                    st.caption("Borderline: close to the cut-off.")
        if feet["L"]["src"] and "estimated" in feet["L"]["src"]:
            st.caption("Estimated from walking load (no footprint measurement for this person).")
    with b.container(border=True, height=340):
        card_title("Your arch index compared with everyone screened")
        if chk is None:
            st.info("Needs labels.csv for the comparison.")
        else:
            fd = chk["feet"]
            fig = go.Figure(go.Histogram(x=fd["ai"], nbinsx=26, marker_color="#cbd2d9", hovertemplate="%{y} feet<extra></extra>"))
            fig.add_vrect(x0=0, x1=HIGH_AI, fillcolor=CLASS_COLORS["high"], opacity=0.08, line_width=0)
            fig.add_vrect(x0=FLAT_AI, x1=1, fillcolor=CLASS_COLORS["flat"], opacity=0.08, line_width=0)
            for side, name, col, pos in (("L", "Left", LEFT_COLOR, "top left"), ("R", "Right", RIGHT_COLOR, "top right")):
                if feet[side]["ai"] is not None:
                    fig.add_vline(x=feet[side]["ai"], line_color=col, line_width=3, annotation_text=name, annotation_position=pos)
            lo, hi = float(fd["ai"].min()) - 0.02, float(fd["ai"].max()) + 0.02
            fig.update_layout(height=270, margin=dict(l=0, r=0, t=20, b=0), xaxis=dict(range=[lo, hi], title="Arch index (shaded: high below 0.21, flat above 0.26)"),
                              yaxis_title="Number of feet", showlegend=False)
            st.plotly_chart(fig, key="user-hist")

    a, b = st.columns(2)
    with a.container(border=True, height=300):
        card_title("Severity")
        if sev_label is None:
            st.info("Not enough data.")
        else:
            severity_donut(sev_level, sev_label, "user-sev")
            st.caption("Worst foot's distance outside the normal arch index range (0.21 to 0.26): "
                       f"{sev_d:.3f}. Mild up to 0.03, moderate up to 0.06, marked above.")
    with b.container(border=True, height=300):
        card_title("Analysis & suggestions")
        for side, name in (("L", "Left"), ("R", "Right")):
            f = feet[side]
            if f["ai"] is None:
                continue
            gap = f["ai"] - FLAT_AI if f["cls"] == "flat" else (HIGH_AI - f["ai"] if f["cls"] == "high" else 0)
            extra = f" ({gap:.3f} beyond the cut-off)" if gap > 0 else ""
            st.markdown(f"- **{name} foot:** {f['cls']} arch, index {f['ai']:.3f}{extra}.")
        mids = [row.get("L_midfoot_load_pct"), row.get("R_midfoot_load_pct")]
        if all(m is not None and not pd.isna(m) for m in mids):
            st.markdown(f"- Walking load through the middle of the foot: left {mids[0]:.1f}%, right {mids[1]:.1f}%.")
            if abs(mids[0] - mids[1]) >= GAP_POINTS:
                st.markdown("- Your two feet share the load differently while walking. This is separate from the footprint result above.")
        if any(f["border"] for f in feet.values()):
            st.markdown("- One foot is borderline, so the class could change with a slightly different measurement.")

    a, b = st.columns(2)
    with a.container(border=True, height=360):
        card_title("Gait pressure timeline")
        tl = get_timeline(pid)
        if tl is None:
            st.info("The pressure timeline appears once the timelines table is built (Admin, Cohort Explorer, Rebuild).")
        else:
            timeline_chart(tl, "user-tl")
            st.caption("How pressure builds and rolls off during one walking step.")
    with b.container(border=True, height=360):
        card_title("Recommendation & history")
        classes = {f["cls"] for f in feet.values() if f["cls"]}
        key = classes.pop() if len(classes) == 1 else ("mixed" if classes else "normal")
        st.write(RECOMMEND[key])
        st.caption(DISCLAIMER)
        st.markdown("**History**")
        st.dataframe(pd.DataFrame({"Date": [row.get("exam_date", "n/a")], "Result": [headline(feet, lab_row)],
                                   "Severity": [sev_label or "-"]}), hide_index=True)


CLASS_TEXT = {"Normal": "Normal arches", "Unilateral": "One flat foot (unilateral)", "Bilateral": "Both feet flat (bilateral)"}
CLASS_ADVICE = {"Normal": "Your walking pressure looks normal. Nothing further is suggested from this screening.", "Unilateral": RECOMMEND["mixed"], "Bilateral": RECOMMEND["flat"]}


@st.cache_resource(show_spinner="Preparing the screening model...")
def _model(coh_mtime: float, lab_mtime: float):
    """The model trained by backend/train.py (saved with joblib); trained on the spot if the file is missing."""
    if MODEL_PATH.exists():
        import joblib
        return joblib.load(MODEL_PATH)
    return fit_final(load_cohort(), load_labels(), "B", "Random Forest")


def _upload_view(rec: dict):
    row, coh = rec["row"], load_cohort()
    st.caption(f"Your recording · uploaded {pd.Timestamp(rec['created'], unit='s').strftime('%d %b %Y')}")
    probs = None
    if coh is not None and has_data() and has_labels():
        probs = predict_person(_model(stamp(), stamp()), row)
    a, b = st.columns([1, 1.6])
    with a.container(border=True, height=330):
        card_title("Your screening estimate")
        if probs:
            top = max(probs, key=probs.get)
            st.markdown(f"<div class='big-result'>{CLASS_TEXT[top]}</div>", unsafe_allow_html=True)
            st.caption(f"The model's confidence: {probs[top]:.0%}")
            st.caption("Estimated from how your weight is spread across each foot while walking. In our study the model is right "
                       "about 7 times in 10, so treat it as a first look only.")
        else:
            st.info("The screening model is not available yet.")
    with b.container(border=True, height=330):
        card_title("How likely each result is")
        if probs:
            fig = go.Figure(go.Bar(x=[probs[c] * 100 for c in CLASS_TEXT], y=[CLASS_TEXT[c] for c in CLASS_TEXT], orientation="h",
                                   marker_color=["#2b6cb0", "#dd9f20", "#d1495b"],
                                   text=[f"{probs[c]:.0%}" for c in CLASS_TEXT], textposition="outside"))
            fig.update_layout(height=270, margin=dict(l=0, r=30, t=5, b=0), xaxis=dict(range=[0, 110], title="Chance (%)"),
                              yaxis=dict(autorange="reversed"))
            st.plotly_chart(fig, key="my-probs")

    c1, c2 = st.columns(2)
    with c1.container(border=True):
        card_title("In plain words")
        for line in plain_words(row, coh):
            st.markdown(line)
    with c2.container(border=True):
        card_title("Where your load goes")
        load_split_chart(row, "my")
        if probs:
            st.markdown("**What to do next**")
            st.write(CLASS_ADVICE[max(probs, key=probs.get)])
        st.caption(DISCLAIMER)

    with st.container(border=True):
        card_title("Pressure maps")
        show_maps(rec["maps"], "my")
    if len(rec["tl"]):
        with st.container(border=True):
            card_title("Gait pressure timeline")
            timeline_chart(rec["tl"], "my-tl")
    for sev, txt in explain_flags(row.get("flags", "")):
        (st.info if sev == "info" else st.warning)(txt)


def _uploader(has_result: bool):
    st.markdown("&nbsp;")
    with st.expander("Upload a new recording" if has_result else "Upload your recording", expanded=not has_result):
        st.write("Drop your **CSV files**: the left walk (like `10_L_T7.csv`), the right walk (`10_R_T8.csv`) "
                 "and the standing scan (`10_Static.csv`). Your result appears straight away and is saved to your account.")
        files = st.file_uploader("CSV files", type="csv", accept_multiple_files=True, key="my_files")
        if not files:
            return
        sig = tuple(sorted((f.name, f.size) for f in files))
        if st.session_state.get("my_sig") == sig:
            return
        with st.spinner("Reading your files..."):
            rec, problems = ingest.read_recording(files)
        if problems:
            for p in problems:
                st.error(p)
            return
        recordings.save(current_user()["id"], rec)
        st.session_state["my_sig"] = sig
        st.rerun()


def page_user():
    if not require_role("participant"):
        return
    st.title("My Result")
    uid = current_user()["id"]
    me = auth.get_user(uid)
    rec = recordings.load(uid)
    linked = me["participant_id"] if me else None
    if rec:
        _upload_view(rec)
    elif linked is not None:
        _linked_view(int(linked))
    else:
        st.info("Welcome! Upload your CSV files below and your result will appear here.")
    _uploader(bool(rec or linked is not None))
