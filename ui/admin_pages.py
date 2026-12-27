"""Design: the pages an admin sees."""
from __future__ import annotations

from backend import extractor as F
from pathlib import Path
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import tempfile
from backend.analysis import build_check, rank_auc
from backend import db
from backend.model import CLASSES, CONFIGS, three_class
from backend.data import (build_maps, build_maps_cached, has_data, has_labels, load_cohort, load_labels, raw_files_index,
                          rebuild_cohort, stamp)
from config import CLASS_COLORS, FLAT_AI, HIGH_AI, LEFT_COLOR, RIGHT_COLOR
from ui.auth_pages import require_role
from ui.components import card_title, class_label, go_report, render_report, tidy


def page_cohort():
    if not require_role("admin"):
        return
    st.title("Cohort Overview")
    df = load_cohort()
    if df is None:
        st.info("No participant data in the database yet. If your participant folders are here, build it now.")
        if st.button("Build the participant table from the folders here", type="primary"):
            st.code(rebuild_cohort())
            st.rerun()
        return

    labels = load_labels()
    if labels is not None:
        df = df.merge(labels, on="participant_id", how="left", suffixes=("", "_label"))

    with st.sidebar:
        st.markdown("**Filters**")
        sexes = sorted(df["sex"].unique())
        pick_sex = st.multiselect("Sex", sexes, default=sexes)
        a_lo, a_hi = int(df["age_years"].min()), int(np.ceil(df["age_years"].max()))
        age = st.slider("Age (years)", a_lo, a_hi, (a_lo, a_hi))
        b_lo, b_hi = int(df["bmi"].min()), int(np.ceil(df["bmi"].max()))
        bmi = st.slider("BMI", b_lo, b_hi, (b_lo, b_hi))
    view = df[df["sex"].isin(pick_sex) & df["age_years"].between(*age) & df["bmi"].between(*bmi)]

    c = st.columns(4)
    with c[0].container(border=True, height=135):
        st.metric("Participants Displayed", f"{len(view)} of {len(df)}")
    with c[1].container(border=True, height=135):
        st.metric("Median Midfoot Load", f"{view['mid_avg'].median():.1f}%" if len(view) else "-",
                  help="Average of the left and right foot, per person")
    with c[2].container(border=True, height=135):
        st.metric("Median Midfoot Load Asymmetry", f"{view['mid_gap'].median():.1f} pp" if len(view) else "-",
                  help="Median absolute difference between the left and right midfoot load percentages across the displayed participants, expressed in percentage points (pp).")
    with c[3].container(border=True, height=135):
        st.metric("Records Flagged for Review", int(view["needs_review"].sum()), help="Participants with a warning on their recording")

    if view.empty:
        st.warning("No participants match these filters.")
        return

    left, right = st.columns(2)
    long = pd.concat([view[["participant_id", "mid_L"]].rename(columns={"mid_L": "v"}).assign(Foot="Left"),
                      view[["participant_id", "mid_R"]].rename(columns={"mid_R": "v"}).assign(Foot="Right")])
    fig = px.histogram(long, x="v", color="Foot", barmode="group", nbins=16,
                       color_discrete_map={"Left": LEFT_COLOR, "Right": RIGHT_COLOR},
                       labels={"v": "Midfoot Load (%)"})
    fig.update_layout(title="Midfoot Load Distribution", height=360,
                      margin=dict(l=0, r=0, t=50, b=0), yaxis_title="Number of feet", legend_title=None)
    with left.container(border=True, height=490):
        st.plotly_chart(fig, key="hist")

    lim = float(np.ceil(max(view["mid_L"].max(), view["mid_R"].max()) / 5) * 5) + 2
    fig = px.scatter(view, x="mid_L", y="mid_R", hover_name="participant_id",
                     color_discrete_sequence=["#486581"],
                     labels={"mid_L": "Left foot midfoot load (%)", "mid_R": "Right foot midfoot load (%)"})
    fig.add_trace(go.Scatter(x=[0, lim], y=[0, lim], mode="lines", line=dict(color="#cbd2d9", dash="dash"),
                             hoverinfo="skip", showlegend=False))
    fig.update_layout(title="Left–Right Midfoot Load Comparison", height=360,
                      margin=dict(l=0, r=0, t=50, b=0), showlegend=False, xaxis=dict(range=[0, lim]), yaxis=dict(range=[0, lim]))
    with right.container(border=True, height=490):
        st.plotly_chart(fig, key="scatter-lr")
        st.caption("Points further from the diagonal line indicate greater differences in midfoot loading between the left and right feet.")

    left, right = st.columns(2)
    fig = px.scatter(view, x="bmi", y="mid_avg", hover_name="participant_id", color_discrete_sequence=["#486581"],
                     labels={"bmi": "BMI (kg/m²)", "mid_avg": "Average midfoot load (%)"})
    fig.update_layout(title="Relationship Between BMI and Midfoot Load", height=340, margin=dict(l=0, r=0, t=50, b=0))
    left_card = left.container(border=True, height=500)
    left_card.plotly_chart(fig, key="scatter-bmi")
    if len(view) > 4:
        r = view["bmi"].corr(view["mid_avg"])
        strength = "weak" if abs(r) < 0.3 else ("moderate" if abs(r) < 0.6 else "strong")
        direction = "positive" if r >= 0 else "negative"
        left_card.caption(f"A {strength} {direction} correlation (r = {r:.2f}) was observed between BMI and average midfoot load within this cohort. "
                          "Participants with a higher BMI tended to show greater midfoot loading. However, this association does not imply causation.")

    with right.container(border=True, height=500):
        card_title("Individual Participant Report")
        pid = st.selectbox("Participant", view["participant_id"].astype(int).tolist(), label_visibility="collapsed")
        st.button("View Report", on_click=go_report, args=(pid,), type="primary")
        st.caption("Refer to the participant table below to identify the corresponding participant ID.")

    with st.container(border=True):
        card_title("Participant Records")
        overview = view[["participant_id", "sex", "age_years", "bmi", "mid_L", "mid_R", "mid_gap", "participant_class",
                         "any_borderline", "needs_review"]].rename(columns={
            "participant_id": "Participant ID", "sex": "Sex", "age_years": "Age (years)", "bmi": "BMI (kg/m²)",
            "mid_L": "Left Midfoot Load (%)", "mid_R": "Right Midfoot Load (%)", "mid_gap": "Midfoot Load Asymmetry (pp)",
            "needs_review": "Data Quality Flag"})
        st.dataframe(tidy(overview.round(1)), hide_index=True)
        st.caption("Classifications are derived from the Arch Index of each foot and retain detailed arch-type information "
                   "beyond the three-class screening model.")

    if labels is not None:
        arch_cols = ["participant_id"] + [f"{s}_{k}" for s in "LR"
                                         for k in ("arch_index", "class", "borderline", "cut_toward_heel", "cut_toward_toes")]
        with st.expander("Detailed Arch Index Analysis"):
            detail = view[[c for c in arch_cols if c in view.columns]].astype(object)
            st.dataframe(tidy(detail.where(detail.notna(), "")).rename(columns={"Participant id": "Participant ID"}), hide_index=True)
        with st.expander("Source Files and Assessment Notes"):
            st.caption("Original CSV filenames and assessment notes associated with each participant's foot measurements.")
            rec_cols = [c for c in ["participant_id", "L_file", "R_file", "Note"] if c in view.columns]
            rec = view[rec_cols].astype(object)
            rec = tidy(rec.where(rec.notna(), "")).rename(columns={
                "Participant id": "Participant ID", "Left Foot File": "Left Foot CSV File",
                "Right Foot File": "Right Foot CSV File", "Note": "Assessment Notes"})
            st.dataframe(rec, hide_index=True)

    st.divider()
    st.markdown("#### Administration")
    with st.expander("Rebuild Participant Records"):
        st.caption("Reprocess all participant CSV files in the data directory and rebuild the corresponding database records.")
        st.warning("**Warning:** Participant records added through Data Upload that are not present in the data directory "
                   "will be overwritten or removed. User accounts, saved results and trained models will remain unchanged.")
        sure = st.checkbox("I understand that existing participant records will be replaced", key="rebuild_ok")
        if st.button("Rebuild Records", disabled=not sure):
            st.code(rebuild_cohort())
            st.session_state["rebuild_ok"] = False
            st.rerun()

def _run_training():
    from backend import train
    with st.spinner("Training and cross-validating (about 3 minutes)..."):
        train.run(repeats=5, log=lambda *_: None)
    st.cache_data.clear()
    st.rerun()


def _supervised_block():
    ev = db.load_evaluation()
    st.subheader("Supervised classification: Normal / Unilateral / Bilateral")
    if ev is None:
        st.info("The models have not been trained yet. Press the button to train and cross-validate them.")
        if st.button("Train and evaluate now", type="primary"):
            _run_training()
        return
    cc = ev["class_counts"]
    st.caption(f"{ev['n_participants']} participants ({ev['n_feet']} feet): Normal {cc['Normal']} (high arches counted as normal), "
               f"Unilateral {cc['Unilateral']}, Bilateral {cc['Bilateral']}. Participant-wise stratified {ev['folds']}-fold cross-validation "
               f"repeated {ev['repeats']} times; hyperparameters chosen by a grid search inside each training part (nested). "
               "Labels come from Fair's arch index.")
    tabs = st.tabs([f"Config {k}: {v}" for k, v in CONFIGS.items()])
    for tab, cfg in zip(tabs, ("A", "B")):
        with tab:
            res = ev["configs"][cfg]
            if cfg == "A":
                st.info("The class labels are a rule on the arch index (flat above 0.26, one or two flat feet), so a model that is given the "
                        "arch index can only show that it recovers that rule. Read this tab as a sanity check, not as discovery.")
            else:
                st.info("The arch index is NOT given to the model. It learns from the walking recording and participant age and BMI alone. "
                        "This is the real learning task, and what the participant upload uses.")
            rows = []
            for m, v in res.items():
                mu, sd = v["mean"], v["sd"]
                rows.append({"Model": m, "Accuracy": f"{mu['accuracy']:.3f} ± {sd['accuracy']:.3f}", "Precision": f"{mu['precision']:.3f}",
                             "Recall": f"{mu['recall']:.3f}", "F1 (macro)": f"{mu['f1']:.3f} ± {sd['f1']:.3f}",
                             "Specificity": f"{mu['specificity']:.3f}", "Kappa": f"{mu['kappa']:.3f}",
                             "AUC (OvR)": "-" if mu["auc"] != mu["auc"] else f"{mu['auc']:.3f}"})
            if cfg == "A":
                rows.append({"Model": "Rule on the arch index (reference)", "Accuracy": "1.000 (by construction)", "Precision": "1.000",
                             "Recall": "1.000", "F1 (macro)": "1.000", "Specificity": "1.000", "Kappa": "1.000", "AUC (OvR)": "-"})
            else:
                rows.append({"Model": "Always guess Normal (reference)", "Accuracy": f"{ev['majority_baseline']:.3f}", "Precision": "-",
                             "Recall": "-", "F1 (macro)": "-", "Specificity": "-", "Kappa": "0.000", "AUC (OvR)": "0.500"})
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            best = ev["best"][cfg]
            left, right = st.columns(2)
            with left:
                pick = st.selectbox("Confusion matrix (average over the test folds)", list(res), index=list(res).index(best), key=f"cm_{cfg}")
                cm = pd.DataFrame(res[pick]["confusion"], index=CLASSES, columns=CLASSES)
                fig = px.imshow(cm.round(1), text_auto=True, color_continuous_scale="Blues", labels=dict(x="Predicted", y="Actual"))
                fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), coloraxis_showscale=False)
                st.plotly_chart(fig, use_container_width=True)
            with right:
                st.markdown(f"**Per class: {pick}**")
                pc = pd.DataFrame(res[pick]["per_class"]).T.round(2)
                pc.columns = ["Precision", "Recall", "F1"]
                st.dataframe(pc)
                st.caption("Tuned settings (most chosen across folds): " + ", ".join(f"{k.split('__')[-1]} = {v}" for k, v in res[pick]["best_params"].items()))
    s, bs = ev["stability"], ev["borderline_split"]
    st.markdown(f"**How firm are the labels?** When Fair's toe cut moves about 8 mm, {s['toward_heel']:.0%} (towards the heel) and "
                f"{s['toward_toes']:.0%} (towards the toes) of participants keep their class; {s['feet_borderline']} of {ev['n_feet']} feet change class "
                f"(marked borderline). The walking-only {bs['model']} is right for {bs['stable_acc']:.0%} of the {bs['n_stable']} participants whose "
                f"labels are firm and {bs['borderline_acc']:.0%} of the {bs['n_borderline']} borderline ones.")
    if st.button("Re-run training and evaluation"):
        _run_training()
    st.divider()


def page_check():
    if not require_role("admin"):
        return
    st.title("Model Evaluation")
    _supervised_block()
    st.write("Fair measured each foot's **arch index** (flat above 0.26, high below 0.21) from the footprint. "
             "Here we test whether the **FreeStep midfoot load** from the walking pass can estimate it, "
             "so a new participant could be screened from the extracted file alone.")
    if not has_data() or not has_labels():
        st.info("Needs the participants and labels tables in the database.")
        return
    chk = build_check(stamp(), stamp())
    if chk is None:
        st.info("The labels table needs the columns from Fair's table (L_arch_index, L_class, R_arch_index, R_class).")
        return
    feet = chk["feet"]
    rho = feet["mid"].corr(feet["ai"], method="spearman")
    flat = feet["fair_class"] == "flat"
    ok = feet["est_class"] == feet["fair_class"]
    c = st.columns(4)
    c[0].metric("Feet with a label", len(feet))
    c[1].metric("Correlation (Spearman)", f"{rho:.2f}", help="1 = perfect, 0 = none. Midfoot load vs Fair's arch index")
    c[2].metric("Flat vs not flat (AUC)", f"{rank_auc(feet['mid'], flat):.2f}",
                help="1.0 perfect, 0.5 guessing. How well midfoot load separates flat feet from the rest")
    c[3].metric("3-class agreement", f"{ok.mean() * 100:.0f}%",
                help="Estimated class (high / normal / flat) equals Fair's class. Each person is predicted from the other people only")

    cmap = {"flat": "#d1495b", "normal": "#2b6cb0", "high": "#dd9f20"}
    fig = px.scatter(feet, x="mid", y="ai", color="fair_class", color_discrete_map=cmap,
                     hover_data=["participant_id", "Foot", "borderline"],
                     labels={"mid": "Midfoot share of load (%)", "ai": "Fair's arch index", "fair_class": "Fair's class"})
    xs = np.array([feet["mid"].min(), feet["mid"].max()])
    fig.add_trace(go.Scatter(x=xs, y=chk["slope"] * xs + chk["intercept"], mode="lines", name="Fitted line",
                             line=dict(color="#52606d", dash="dash")))
    for y in (HIGH_AI, FLAT_AI):
        fig.add_hline(y=y, line_color="#cbd2d9", line_width=1)
    fig.update_layout(height=420, margin=dict(l=0, r=0, t=20, b=0), legend_title=None)
    st.plotly_chart(fig, key="check-scatter")

    order = ["high", "normal", "flat"]
    tab = pd.crosstab(feet["fair_class"], feet["est_class"]).reindex(index=order, columns=order, fill_value=0)
    tab.index.name = "Fair says (down) / estimate says (across)"
    left, right = st.columns([1, 1.4])
    left.markdown("**Agreement table**")
    left.dataframe(tab)
    miss = feet[~ok].copy()
    miss["Borderline"] = miss["borderline"]
    right.markdown(f"**Feet where the estimate disagrees ({len(miss)})**")
    right.dataframe(miss[["participant_id", "Foot", "fair_class", "est_class", "ai", "est_ai", "Borderline"]].rename(columns={
        "participant_id": "ID", "fair_class": "Fair", "est_class": "Estimate", "ai": "Arch index", "est_ai": "Estimated"}).round(3),
        hide_index=True)
    st.caption("Honest limits: 52 people and one midfoot number per foot. The estimate is a screening hint to speed up review, "
               "not a diagnosis. The arch index from Fair stays the reference.")


def page_upload():
    if not require_role("admin"):
        return
    st.title("Upload & extract")
    st.write("Drop in **one participant's CSV files**: the left walk (`10_L_T7.csv`), the right walk "
             "(`10_R_T8.csv`) and the standing scan (`10_Static.csv`). The numbers are extracted and shown below.")
    files = st.file_uploader("CSV files", type="csv", accept_multiple_files=True)
    if not files:
        return

    parsed = {}
    problems = []
    for f in files:
        m = F.FNAME.match(f.name)
        if not m:
            problems.append(f"'{f.name}' does not look like a participant file (expected names like 10_L_T7.csv).")
            continue
        kind = "S" if m.group(4) else m.group(2).upper()
        parsed.setdefault(kind, []).append((int(m.group(1)), f))
    ids = {pid for lst in parsed.values() for pid, _ in lst}
    if len(ids) > 1:
        problems.append(f"These files belong to different participants ({sorted(ids)}). Upload one participant at a time.")
    for kind, name in (("L", "left walk"), ("R", "right walk"), ("S", "standing scan")):
        n = len(parsed.get(kind, []))
        if n != 1:
            problems.append(f"Need exactly one {name} file, found {n}.")
    if problems:
        for p in problems:
            st.error(p)
        return

    pid = ids.pop()
    signature = tuple(sorted((f.name, f.size) for f in files))
    if st.session_state.get("upload_sig") != signature:
        with st.spinner("Reading the files..."):
            with tempfile.TemporaryDirectory() as tmp:
                paths = {}
                for kind, lst in parsed.items():
                    _, f = lst[0]
                    p = Path(tmp) / f.name
                    p.write_bytes(f.getvalue())
                    paths[kind] = [str(p)]
                row = F.participant_row(pid, paths)
                tl_rows = F.timeline_rows(pid, paths)
                maps = build_maps(paths["L"][0], paths["R"][0], paths["S"][0])
        st.session_state.update(upload_sig=signature, upload_row=row, upload_maps=maps,
                                upload_tl=pd.DataFrame(tl_rows, columns=F.TIMELINE_COLS))

    row, maps = st.session_state["upload_row"], st.session_state["upload_maps"]
    st.success(f"Extracted participant {pid}.")
    render_report(row, load_cohort(), None, maps, key="upload", tl=st.session_state.get("upload_tl"))

    st.divider()
    st.markdown("**Add to the cohort**")
    coh_now = db.read_table("participants")
    exists = coh_now is not None and pid in coh_now["participant_id"].values
    if st.button(f"{'Replace' if exists else 'Add'} participant {pid} in the database"):
        n = db.replace_participant(row, st.session_state.get("upload_tl"))
        st.cache_data.clear()
        st.success(f"Saved. The database now has {n} participants. A new participant has no arch index label until Fair's value is added.")


def page_report():
    if not require_role("admin"):
        return
    st.title("Participant report")
    df = load_cohort()
    if df is None:
        st.info("No participants.csv yet. Build it from the Cohort dashboard page.")
        return
    ids = df["participant_id"].astype(int).tolist()
    if st.session_state.get("report_pid") not in ids:
        st.session_state["report_pid"] = ids[0]
    pid = st.selectbox("Participant", ids, key="report_pid")
    row = df[df["participant_id"] == pid].iloc[0].to_dict()

    labels = load_labels()
    lab_row = None
    if labels is not None:
        hit = labels[labels["participant_id"] == pid]
        lab_row = hit.iloc[0] if len(hit) else None

    maps = None
    found = raw_files_index().get(pid, {})
    if all(len(found.get(k, [])) == 1 for k in ("L", "R", "S")):
        maps = build_maps_cached(found["L"][0], found["R"][0], found["S"][0])
    render_report(row, df, lab_row, maps, key="report")
    if maps is None:
        st.caption("Pressure maps are shown when this participant's three raw CSV files are in a folder under this app.")


def _set_page(n: int):
    st.session_state["admin_pg"] = n


def _show_date(v) -> str:
    """6/29/2026 (as stored) -> 29/6/2026."""
    d = pd.to_datetime(v, format="%m/%d/%Y", errors="coerce")
    return f"{d.day}/{d.month}/{d.year}" if pd.notna(d) else str(v)

def page_admin():
    if not require_role("admin"):
        return
    st.title("Dashboard Overview")
    st.caption("Summary of participant assessments and classification performance.")
    coh, lab = load_cohort(), load_labels()
    if coh is None:
        st.info("No participant data yet. Build it from the Cohort Explorer page.")
        return
    chk = build_check(stamp(), stamp()) if has_labels() else None
    df = coh.merge(lab, on="participant_id", how="left") if lab is not None else coh.copy()
    if "participant_class" not in df.columns:
        df["participant_class"] = np.nan

    # the saved result of the nested cross-validation (Configuration B, best model), not a number typed in here
    ev = db.load_evaluation()
    best = res = None
    if ev is not None:
        best = ev["best"]["B"]
        res = ev["configs"]["B"][best]

    c = st.columns(4)
    with c[0].container(border=True, height=135):
        st.metric("Total Participants", len(df))
    with c[1].container(border=True, height=135):
        st.metric("Arch Index Labels", int(df["participant_class"].notna().sum()))
    with c[2].container(border=True, height=135):
        st.metric("Records Flagged for Review", int(df["needs_review"].sum()), help="Participants with a warning on their recording")
    with c[3].container(border=True, height=135):
        st.metric("Cross-Validated Accuracy", f"{res['mean']['accuracy'] * 100:.1f}%" if res else "-",
                  help="Random Forest, walking-pressure and demographic features, nested cross-validation")

    with st.container(border=True):
        card_title("Mean Arch Index by Assessment Date")
        if chk is None:
            st.info("Needs the labels table.")
        else:
            per = chk["feet"].groupby("participant_id")["ai"].mean().rename("ai").reset_index().merge(
                coh[["participant_id", "exam_date"]], on="participant_id")
            per["date"] = pd.to_datetime(per["exam_date"], format="%m/%d/%Y", errors="coerce")
            tr = per.dropna(subset=["date"]).groupby("date").agg(ai=("ai", "mean"), n=("ai", "size")).reset_index()
            fig = go.Figure(go.Scatter(x=tr["date"], y=tr["ai"], mode="markers", name="Mean Arch Index",
                                       marker=dict(size=10, color="#486581"), customdata=tr["n"],
                                       hovertemplate="%{x|%d %b %Y}<br>Mean Arch Index: %{y:.3f}<br>"
                                                     "Participants assessed: %{customdata}<extra></extra>"))
            fig.add_hrect(y0=HIGH_AI, y1=FLAT_AI, fillcolor=CLASS_COLORS["normal"], opacity=0.10, line_width=0)
            fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(symbol="square", size=12, color="#bcd0e8"),
                                     name=f"Normal Arch Index range ({HIGH_AI:.2f}–{FLAT_AI:.2f})"))
            fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="Mean Arch Index", xaxis_title=None,
                              legend=dict(orientation="h", y=-0.12, x=0, title=None))
            st.plotly_chart(fig, key="admin-trend")
            st.caption("Each point represents the mean Arch Index of participants assessed on the corresponding date. "
                       "The measurements represent cross-sectional assessments rather than longitudinal changes.")

    a, b = st.columns([1.3, 1])
    with a.container(border=True, height=420):
        card_title("Participant Class Distribution")
        if lab is None or "L_class" not in df.columns or df["L_class"].isna().all():
            st.info("Needs the labels table.")
        else:
            three = three_class(df.dropna(subset=["L_class", "R_class"]))
            names = {"Normal": "Normal (non-flat foot)", "Unilateral": "Unilateral Flat Foot", "Bilateral": "Bilateral Flat Foot"}
            colors = {"Normal": "#2b6cb0", "Unilateral": "#dd9f20", "Bilateral": "#d1495b"}
            total = len(three)
            html = ""
            for k in CLASSES:
                n = int((three == k).sum())
                pct = 100 * n / total if total else 0
                html += (f"<div class='dist-row'><span>{names[k]}</span><b>{n} ({pct:.1f}%)</b></div>"
                         f"<div class='dist-track'><div class='dist-fill' style='width:{pct:.1f}%;background:{colors[k]}'></div></div>")
            st.markdown(html, unsafe_allow_html=True)
            st.caption(f"Based on Arch Index-derived labels from {total} participants. "
                       "The Normal class includes high-arched feet without flat foot.")
    with b.container(border=True, height=420):
        card_title("Cross-Validated Classification Accuracy")
        if res is None:
            st.info("The models have not been trained yet. Open Model Evaluation to train them.")
        else:
            acc = float(res["mean"]["accuracy"])
            fig = go.Figure(go.Pie(values=[acc, 1 - acc], hole=0.72, sort=False, direction="clockwise", marker=dict(colors=["#486581", "#e4e7eb"]),
                                   textinfo="none", hoverinfo="skip", showlegend=False))
            fig.update_layout(height=170, margin=dict(l=0, r=0, t=0, b=0),
                              annotations=[dict(text=f"<b>{acc * 100:.1f}%</b>", x=0.5, y=0.5, showarrow=False, font=dict(size=22))])
            st.plotly_chart(fig, key="admin-acc")
            st.markdown(f"<div class='dist-row'><span>Macro F1-score</span><b>{res['mean']['f1']:.3f}</b></div>"
                        f"<div class='dist-row'><span>Unilateral recall</span><b>{res['per_class']['Unilateral']['recall']:.3f}</b></div>",
                        unsafe_allow_html=True)
            st.caption("Classification accuracy of the Random Forest model using walking-pressure and demographic features, "
                       "evaluated through nested cross-validation.")

    with st.container(border=True):
        card_title("Participant Records")
        with st.container(key="rec_top"):  # the key lets app.css keep the two buttons next to each other
            top = st.columns([10, 1, 2], gap="small")
        search = top[0].text_input("Search", label_visibility="collapsed",
                                   placeholder="Search by participant ID, date, classification or sex")
        top[1].button(":material/search:", key="rec_search_btn", help="Search")  # clicking it applies the typed text
        view = df.copy()
        view["Classification"] = view["participant_class"].fillna("not labelled").map(class_label)
        view["Date"] = view["exam_date"].map(_show_date)
        query = search.strip().lower()
        if query:
            searchable = (view["participant_id"].astype(str) + " " + view["Date"] + " "
                          + view["Classification"].str.lower() + " " + view["sex"].fillna("").astype(str).str.lower())
            view = view[searchable.str.lower().str.contains(query, regex=False)]
        out = view[["participant_id", "Date", "Classification", "sex", "age_years", "bmi", "mid_L", "mid_R"]].rename(columns={
            "participant_id": "Participant ID", "Date": "Assessment Date", "Classification": "Arch Index-Based Classification",
            "sex": "Sex", "age_years": "Age (years)", "bmi": "BMI (kg/m²)",
            "mid_L": "Left Midfoot Load (%)", "mid_R": "Right Midfoot Load (%)"}).round(1)
        top[2].download_button("Export CSV", out.to_csv(index=False), "participants_overview.csv", "text/csv", width="stretch")
        per_page = 8
        pages = max(1, int(np.ceil(len(out) / per_page)))
        pg = min(max(st.session_state.get("admin_pg", 1), 1), pages)  # a new search can leave fewer pages
        st.session_state["admin_pg"] = pg
        if out.empty:
            st.info("No participants match your search.")
        chunk = out.iloc[(pg - 1) * per_page: pg * per_page]
        widths = [1, 1.4, 2.4, 1.2]
        with st.container(key="rec_rows"):
            head = st.columns(widths)
            for h, t in zip(head, ["Participant ID", "Assessment Date", "Arch Index-Based Classification", "Action"]):
                h.markdown(f"**{t}**")
            for _, r in chunk.iterrows():
                pid = int(r["Participant ID"])
                with st.container(key=f"recrow_{pid}"):
                    cc = st.columns(widths)
                    cc[0].markdown(str(pid))
                    cc[1].markdown(r["Assessment Date"])
                    cc[2].markdown(r["Arch Index-Based Classification"])
                    cc[3].button("View Report", key=f"scan{pid}", on_click=go_report, args=(pid,))
        with st.container(key="rec_pager"):
            foot = st.columns([6, 0.6, 1.4, 0.6], vertical_alignment="center")
        foot[0].caption(f"{len(out)} participants")
        foot[1].button(":material/chevron_left:", key="pg_prev", disabled=pg <= 1, on_click=_set_page, args=(pg - 1,), help="Previous page")
        foot[2].markdown(f"<div style='text-align:center'>{pg} of {pages}</div>", unsafe_allow_html=True)
        foot[3].button(":material/chevron_right:", key="pg_next", disabled=pg >= pages, on_click=_set_page, args=(pg + 1,), help="Next page")