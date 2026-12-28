"""Design: the page a participant sees."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from backend.analysis import arch_for, build_check, headline, severity
from backend.data import get_timeline, load_cohort, load_labels
from backend.data import has_data, has_labels, stamp
from config import CLASS_COLORS, DISCLAIMER, FLAT_AI, GAP_POINTS, HIGH_AI, LEFT_COLOR, MODEL_PATH, RECOMMEND, RIGHT_COLOR
from backend import auth, db, ingest, recordings
from backend.model import fit_final, predict_person
from backend.analysis import plain_words
from backend.data import explain_flags
from ui.components import load_split_chart, show_maps
from ui.auth_pages import current_user, require_role
from ui.components import card_title, severity_donut, timeline_chart, show_flag, timeline_chart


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


CLASS_HEADLINE = {"Normal": "No Flat Foot Detected", "Unilateral": "Possible Flat Foot on One Side", "Bilateral": "Possible Flat Foot on Both Sides"}
CLASS_SUMMARY = {
    "Normal": "Your walking measurements are most consistent with the non-flat-foot category in our screening model.",
    "Unilateral": "Your walking measurements are most consistent with a flat foot pattern affecting one foot in our screening model.",
    "Bilateral": "Your walking measurements are most consistent with a flat foot pattern affecting both feet in our screening model."}
CLASS_BAR = {"Normal": "No Flat Foot", "Unilateral": "Flat Foot on One Side", "Bilateral": "Flat Foot on Both Sides"}
CLASS_ADVICE = {
    "Normal": "No flat foot pattern was identified by this screening model. If you experience persistent foot pain, discomfort or "
              "difficulty walking, consider seeking advice from a qualified healthcare professional.",
    "Unilateral": "Your measurements suggest a possible flat foot pattern affecting one foot. Consider seeking a professional foot "
                  "assessment for further evaluation.",
    "Bilateral": "Your measurements suggest a possible flat foot pattern affecting both feet. Consider seeking a professional foot "
                 "assessment for further evaluation."}
FEET_ICON = ("<svg width='34' height='34' viewBox='0 0 24 24' fill='none' stroke='#152c70' stroke-width='1.6'>"
             "<ellipse cx='8' cy='9' rx='3' ry='5'/><ellipse cx='8' cy='18' rx='2' ry='2.2'/>"
             "<ellipse cx='16.5' cy='6.5' rx='3' ry='5'/><ellipse cx='16.5' cy='15.5' rx='2' ry='2.2'/></svg>")


@st.cache_resource(show_spinner="Preparing the screening model...")
def _model(coh_mtime: float, lab_mtime: float):
    """The model trained by backend/train.py (saved with joblib); trained on the spot if the file is missing."""
    if MODEL_PATH.exists():
        import joblib
        return joblib.load(MODEL_PATH)
    return fit_final(load_cohort(), load_labels(), "B", "Random Forest")


def _model_accuracy():
    """Overall accuracy of the screening model from the saved evaluation (None if it has not been run)."""
    try:
        ev = db.load_evaluation()
        return ev["configs"]["B"][ev["best"]["B"]]["mean"]["accuracy"]
    except Exception:
        return None


def _foot_card(title: str, row: dict, side: str) -> str:
    fore, mid, rear = (row.get(f"{side}_{z}_load_pct") for z in ("forefoot", "midfoot", "rearfoot"))
    if mid is None or pd.isna(mid):
        return ""
    return (f"<div class='res-foot'><div class='res-h'>{title}</div><div class='res-sub'>Arch area load</div>"
            f"<div class='res-big'>{mid:.1f}%</div><div class='res-line'></div>"
            f"<div class='res-row'><span>Front of foot</span><span>{fore:.1f}%</span></div>"
            f"<div class='res-row'><span>Heel</span><span>{rear:.1f}%</span></div></div>")


def _upload_view(rec: dict):
    row, coh = rec["row"], load_cohort()
    when = pd.Timestamp(rec["created"], unit="s")
    st.caption(f":material/calendar_today: Recording uploaded on {when.day} {when:%B %Y}")
    probs = None
    if coh is not None and has_data() and has_labels():
        probs = predict_person(_model(stamp(), stamp()), row)
    if not probs:
        st.info("The screening model is not available yet.")
    else:
        top = max(probs, key=probs.get)
        with st.container(border=True):
            st.caption("Your Screening Result")
            st.markdown(f"<div class='res-head'><div class='res-icon'>{FEET_ICON}</div><div><div class='res-title'>{CLASS_HEADLINE[top]}</div>"
                        f"<div class='res-prob'>Model-Estimated Probability: {probs[top]:.0%}</div></div></div>", unsafe_allow_html=True)
            st.divider()
            st.write(CLASS_SUMMARY[top])
            st.caption("This is a preliminary screening result, not a medical diagnosis. The probabilities are model estimates and "
                       "have not been clinically validated.", icon=":material/info:")
            if probs[top] < 0.5:
                st.caption("The model is not very confident about this result: its highest probability is below 50%.")
            with st.expander("How reliable is this result?"):
                acc = _model_accuracy()
                share = f"approximately {acc * 100:.0f}% overall classification accuracy" if acc else "moderate overall classification accuracy"
                st.write("In our study, the model achieved {share}, although its ability to identify flat foot on one side was limited.")

        with st.container(border=True):
            card_title("Your Screening Probabilities")
            html = ""
            for c, colour in zip(CLASS_BAR, ("#2b6cb0", "#dd9f20", "#d1495b")):
                html += (f"<div class='dist-row'><span>{CLASS_BAR[c]}</span><b>{probs[c]:.0%}</b></div>"
                         f"<div class='dist-track'><div class='dist-fill' style='width:{probs[c] * 100:.1f}%;background:{colour}'></div></div>")
            st.markdown(html, unsafe_allow_html=True)

    with st.container(border=True):
        card_title("Understanding Your Results")
        l, r = st.columns(2)
        l.markdown(_foot_card("Left Foot", row, "L"), unsafe_allow_html=True)
        r.markdown(_foot_card("Right Foot", row, "R"), unsafe_allow_html=True)
        lm, rm = row.get("L_midfoot_load_pct"), row.get("R_midfoot_load_pct")
        if all(m is not None and not pd.isna(m) for m in (lm, rm)):
            st.divider()
            gap = abs(lm - rm)
            if round(gap, 1) == 0:
                st.write("Your left and right feet carry the same load through the arch area.")
            else:
                hi, lo = ("right", "left") if rm > lm else ("left", "right")
                st.write(f"Your {hi} foot carries {gap:.1f} percentage points more load through the arch area than your {lo} foot.")

    with st.container(border=True):
        card_title("Your Foot Load Distribution")
        load_split_chart(row, "my", plain=True)

    if probs:
        with st.container(border=True):
            card_title("Recommended Next Steps")
            st.write(CLASS_ADVICE[top])

    with st.expander("Your Foot Pressure Maps"):
        st.write("See how pressure is distributed across your feet.")
        show_maps(rec["maps"], "my", plain=True)
    if len(rec["tl"]):
        with st.expander("Pressure During Walking"):
            st.write("Explore how pressure changes throughout each step.")
            timeline_chart(rec["tl"], "my-tl", plain=True)
    for sev, txt in explain_flags(row.get("flags", "")):
        show_flag(sev, txt)


def _uploader(has_result: bool):
    st.write("")
    with st.expander("Upload a New Recording" if has_result else "Upload Your Recording", expanded=not has_result):
        st.write("Upload the three CSV files provided during your foot assessment to generate a screening result.")
        st.markdown("- Left foot walking recording\n- Right foot walking recording\n- Standing recording (both feet)")
        st.caption("File names look like `10_L_T7.csv`, `10_R_T8.csv` and `10_Static.csv`.")
        files = st.file_uploader("CSV files", type="csv", accept_multiple_files=True, key="my_files", label_visibility="collapsed")
        st.caption("Your screening result will be processed and saved to your account.")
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
    st.title("My Results")
    st.caption("Understand your foot assessment and walking pressure patterns.")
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
