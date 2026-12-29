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
from ui.components import PERSON_ICON, arch_type, card_title, class_label, go_report, render_report, tidy


def page_cohort():
    if not require_role("admin"):
        return
    st.title("Cohort Overview")
    st.caption("Explore cohort demographics, biomechanical measurements and Arch Index-based classifications.")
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

    sexes = sorted(df["sex"].unique())
    a_lo, a_hi = int(df["age_years"].min()), int(np.ceil(df["age_years"].max()))
    b_lo, b_hi = int(df["bmi"].min()), int(np.ceil(df["bmi"].max()))

    def reset_filters():
        st.session_state["f_sex"], st.session_state["f_age"], st.session_state["f_bmi"] = sexes, (a_lo, a_hi), (b_lo, b_hi)

    with st.sidebar:
        st.markdown("<div class='sf-filters'>Filters</div>", unsafe_allow_html=True)
        pick_sex = st.multiselect("Sex", sexes, default=sexes, key="f_sex")
        age = st.slider("Age (years)", a_lo, a_hi, (a_lo, a_hi), key="f_age")
        bmi = st.slider("BMI (kg/m²)", b_lo, b_hi, (b_lo, b_hi), key="f_bmi")
        st.button("Reset Filters", on_click=reset_filters, icon=":material/restart_alt:", use_container_width=True, key="reset_filters")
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

    # Row 1: two equal cards side by side
    left, right = st.columns(2)
    long = pd.concat([view[["participant_id", "mid_L"]].rename(columns={"mid_L": "v"}).assign(Foot="Left"),
                      view[["participant_id", "mid_R"]].rename(columns={"mid_R": "v"}).assign(Foot="Right")])
    fig = px.histogram(long, x="v", color="Foot", barmode="group", nbins=16,
                       color_discrete_map={"Left": LEFT_COLOR, "Right": RIGHT_COLOR},
                       labels={"v": "Midfoot Load (%)"})
    fig.update_layout(title="Midfoot Load Distribution", height=330,
                      margin=dict(l=0, r=0, t=50, b=0), yaxis_title="Number of feet", legend_title=None)
    with left.container(border=True, height=450):
        st.plotly_chart(fig, key="hist")
        st.caption("Distribution of midfoot load percentages across the left and right feet of the selected cohort.")

    lim = float(np.ceil(max(view["mid_L"].max(), view["mid_R"].max()) / 5) * 5) + 2
    fig = px.scatter(view, x="mid_L", y="mid_R", hover_name="participant_id",
                     color_discrete_sequence=["#486581"],
                     labels={"mid_L": "Left foot midfoot load (%)", "mid_R": "Right foot midfoot load (%)"})
    fig.add_trace(go.Scatter(x=[0, lim], y=[0, lim], mode="lines", line=dict(color="#cbd2d9", dash="dash"),
                             hoverinfo="skip", showlegend=False))
    fig.update_layout(title="Left–Right Midfoot Load Comparison", height=330,
                      margin=dict(l=0, r=0, t=50, b=0), showlegend=False, xaxis=dict(range=[0, lim]), yaxis=dict(range=[0, lim]))
    with right.container(border=True, height=450):
        st.plotly_chart(fig, key="scatter-lr")
        st.caption("Points further from the diagonal line indicate greater differences in midfoot loading between the left and right feet.")
   
    # Row 2: a separate row, again two equal cards side by side
    left, right = st.columns(2)
    fig = px.scatter(view, x="bmi", y="mid_avg", hover_name="participant_id", color_discrete_sequence=["#486581"],
                     labels={"bmi": "BMI (kg/m²)", "mid_avg": "Average midfoot load (%)"})
    fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0))
    with left.container(border=True, height=560):
        card_title("Relationship Between BMI and Midfoot Load")
        if len(view) > 4:
            r = view["bmi"].corr(view["mid_avg"])
            strength = "weak" if abs(r) < 0.3 else ("moderate" if abs(r) < 0.6 else "strong")
            direction = "positive" if r >= 0 else "negative"
            st.markdown(f"<div class='corr-row'><span class='corr-val'>{r:.2f}</span><span class='corr-txt'>{strength.capitalize()} {direction} correlation</span></div>",
                        unsafe_allow_html=True)
            st.caption("Pearson correlation coefficient (r) between BMI and average midfoot load.")
        st.plotly_chart(fig, key="scatter-bmi")
        if len(view) > 4:
            if abs(r) < 0.3:
                st.caption("Little association between BMI and midfoot load was observed within this cohort. This association does not imply causation.")
            else:
                more = "greater" if r > 0 else "lower"
                st.caption(f"Higher BMI was associated with {more} midfoot loading within this cohort. This association does not imply causation.")

    with right.container(border=True, height=560):
        card_title("Participant Report Preview")
        st.caption("Select a participant to preview their assessment and access the full report.")
        pid = st.selectbox("Participant", view["participant_id"].astype(int).tolist(), format_func=lambda i: f"Participant {i}",
                           label_visibility="collapsed")
        pr = view[view["participant_id"] == pid].iloc[0]

        def fmt(v, f):
            return "Not recorded" if v is None or pd.isna(v) else format(float(v), f)
        sex = pr.get("sex")
        sex = "Not recorded" if sex is None or pd.isna(sex) else str(sex).capitalize()
        klass = pr.get("participant_class")
        klass = class_label(klass) if isinstance(klass, str) else "Not available"
        st.markdown(f"<div class='pv-box'><div class='pv-head'><div class='pv-av'>{PERSON_ICON}</div><b>Participant {pid}</b></div>"
                    f"<div class='pv-grid'><div><span>Sex</span><b>{sex}</b></div><div><span>Age (years)</span><b>{fmt(pr.get('age_years'), '.1f')}</b></div>"
                    f"<div><span>BMI (kg/m²)</span><b>{fmt(pr.get('bmi'), '.1f')}</b></div></div><div class='pv-line'></div>"
                    f"<span class='pv-lab'>Arch Index-Based Classification</span><div class='pv-class'>{klass}</div>"
                    f"<div class='pv-grid2'><div><span>Left Arch Index</span><b>{fmt(pr.get('L_arch_index'), '.3f')}</b></div>"
                    f"<div><span>Right Arch Index</span><b>{fmt(pr.get('R_arch_index'), '.3f')}</b></div></div></div>", unsafe_allow_html=True)
        st.button("View Full Report", on_click=go_report, args=(pid,), type="primary", icon=":material/description:", use_container_width=True)

        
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
            detail = view[[c for c in arch_cols if c in view.columns]].round(3).astype(object)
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
    st.markdown("#### Database Maintenance")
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

TARGET_F1, TARGET_UNILATERAL_RECALL = 0.80, 0.70   # the project targets for Configuration B (Section 3.5.1 of the report)
WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def _w(n: int) -> str:
    return WORDS.get(n, str(n))


def _supervised_block():
    ev = db.load_evaluation()
    if ev is None:
        st.info("The models have not been trained yet. Press the button to train and cross-validate them.")
        if st.button("Train and evaluate now", type="primary"):
            _run_training()
        return
    cc = ev["class_counts"]
    n_models = len(ev["configs"]["B"])
    with st.container(border=True):
        card_title("Evaluation Overview")
        top = st.columns(3)
        top[0].metric("Participants", ev["n_participants"])
        top[1].metric("Feet Analysed", ev["n_feet"])
        top[2].metric("Classifiers", n_models)
        bot = st.columns(3)
        bot[0].metric("Outer CV Folds", f"{ev['folds']} × {ev['repeats']}")
        bot[1].metric("Inner CV Folds", ev["inner_folds"])
        bot[2].metric("Feature Configurations", len(ev["configs"]))
        st.divider()
        st.write(f"The classification models were evaluated using data from {ev['n_participants']} participants ({ev['n_feet']} feet), "
                 f"comprising {cc['Normal']} Normal, {_w(cc['Unilateral'])} Unilateral Flat Foot and {cc['Bilateral']} Bilateral Flat Foot cases. "
                 f"Nested, participant-wise stratified cross-validation was performed using {_w(ev['folds'])} outer folds repeated "
                 f"{_w(ev['repeats'])} times and a {_w(ev['inner_folds'])}-fold inner grid search for hyperparameter optimisation. "
                 "Reference class labels were derived from the footprint-based Arch Index.")

    st.markdown("#### Three-Class Flat Foot Classification")
    labels = {"A": "Configuration A: Arch Index + Demographics", "B": "Configuration B: Walking Pressure + Demographics"}
    tabs = st.tabs([labels[k] for k in CONFIGS])
    for tab, cfg in zip(tabs, ("A", "B")):
        with tab:
            res = ev["configs"][cfg]
            best = ev["best"][cfg]
            if cfg == "A":
                st.info("Configuration A includes the Arch Index, which was also used to establish the reference class labels. Therefore, this "
                        "configuration evaluates the models' ability to reproduce the predefined classification rule rather than independent "
                        "screening performance.")
            else:
                st.info("Configuration B excludes the Arch Index and uses walking-pressure and demographic features to evaluate classification "
                        "performance without direct reliance on the labelling variable.")

            mu = res[best]["mean"]
            uni = res[best]["per_class"]["Unilateral"]["recall"]
            with st.container(border=True):
                head = st.columns([3, 1])
                with head[0]:
                    card_title(best)
                head[1].caption("Selected model")
                m = st.columns(4)
                m[0].metric("Accuracy", f"{mu['accuracy'] * 100:.1f}%")
                m[1].metric("Macro F1-score", f"{mu['f1']:.3f}")
                m[2].metric("AUC (OvR)", f"{mu['auc']:.3f}")
                m[3].metric("Unilateral Recall", f"{uni:.3f}")
                st.caption(f"Highest macro F1-score among the evaluated Configuration {cfg} classifiers.")
                if cfg == "B":
                    if mu["f1"] >= TARGET_F1 and uni >= TARGET_UNILATERAL_RECALL:
                        st.success("The predefined macro F1-score and unilateral recall targets were achieved.")
                    else:
                        st.warning("The predefined macro F1-score and unilateral recall targets were not achieved.")

            rows = []
            for name, v in res.items():
                mean, sd = v["mean"], v["sd"]
                rows.append({"Model": name, "Accuracy": f"{mean['accuracy']:.3f} ± {sd['accuracy']:.3f}",
                             "Macro Precision": f"{mean['precision']:.3f}", "Macro Recall": f"{mean['recall']:.3f}",
                             "Macro F1-score": f"{mean['f1']:.3f} ± {sd['f1']:.3f}", "Macro Specificity": f"{mean['specificity']:.3f}",
                             "Cohen's κ": f"{mean['kappa']:.3f}",
                             "AUC (OvR)": "-" if mean["auc"] != mean["auc"] else f"{mean['auc']:.3f}"})
            if cfg == "A":
                rb = ev["rule_baseline"]["accuracy"]  # the rule reproduces its own labels, so every metric (AUC included) equals this
                v = f"{rb:.3f}" if rb == 1.0 else "-"
                rows.append({"Model": "Arch Index-Based Rule Baseline", "Accuracy": f"{rb:.3f}", "Macro Precision": v,
                             "Macro Recall": v, "Macro F1-score": v, "Macro Specificity": v, "Cohen's κ": v, "AUC (OvR)": v})
            else:
                rows.append({"Model": "Always guess Normal (reference)", "Accuracy": f"{ev['majority_baseline']:.3f}", "Macro Precision": "-",
                             "Macro Recall": "-", "Macro F1-score": "-", "Macro Specificity": "-", "Cohen's κ": "0.000", "AUC (OvR)": "0.500"})
            with st.container(border=True):
                card_title("Classifier Performance Comparison")
                st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
                if cfg == "A":
                    st.caption("The Arch Index-based rule defines the reference labels, so it reproduces them exactly and every metric, "
                               "including AUC, is 1.000 by construction.")

            with st.container(border=True):
                card_title("Classification Performance")
                names = list(res)
                fig = go.Figure()
                for label, k, colour in (("Accuracy", "accuracy", "#2b6cb0"), ("Macro F1-score", "f1", "#8aa5b8")):
                    vals = [res[n]["mean"][k] * 100 for n in names]
                    fig.add_bar(y=names, x=vals, name=label, orientation="h", marker_color=colour,
                                text=[f"{v:.1f}%" for v in vals], textposition="outside", cliponaxis=False)
                fig.update_layout(barmode="group", height=90 * len(names) + 90, margin=dict(l=0, r=60, t=10, b=0),
                                  xaxis=dict(range=[0, 100], title="Score (%)"), yaxis=dict(autorange="reversed"),
                                  legend=dict(orientation="h", y=-0.2, title=None))
                st.plotly_chart(fig, key=f"perf_{cfg}")

            with st.container(border=True):
                card_title("Confusion Matrix and Per-Class Performance")
                pick = st.selectbox("Classifier", list(res), index=list(res).index(best), key=f"cm_{cfg}", label_visibility="collapsed")
                left, right = st.columns(2)
                with left:
                    st.markdown("**Mean Confusion Matrix**")
                    cm = pd.DataFrame(res[pick]["confusion"], index=CLASSES, columns=CLASSES)
                    fig = px.imshow(cm.round(1), text_auto=True, color_continuous_scale="Blues",
                                    labels=dict(x="Predicted Class", y="Actual Class"))
                    fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), coloraxis_showscale=False)
                    st.plotly_chart(fig, key=f"cmplot_{cfg}")
                with right:
                    st.markdown(f"**Per-Class Performance: {pick}**")
                    pc = pd.DataFrame(res[pick]["per_class"]).T.round(2)
                    pc.columns = ["Precision", "Recall", "F1-score"]
                    st.dataframe(pc)
                    st.caption("Most Frequently Selected Hyperparameters: "
                               + ", ".join(f"{k.split('__')[-1]} = {v}" for k, v in res[pick]["best_params"].items()))

    s, bs = ev["stability"], ev["borderline_split"]
    n_feet, n_border = ev["n_feet"], s["feet_borderline"]
    with st.container(border=True):
        card_title("Arch Index Label Stability")
        c = st.columns(2)
        c[0].metric("Stable Foot Classifications", f"{s['feet_stable']:.1%}")
        c[0].caption(f"{n_feet - n_border} of {n_feet} feet")
        c[1].metric("Borderline Feet", n_border)
        c[1].caption(f"{n_border / n_feet:.1%} of all feet")
        st.divider()
        st.markdown(f"**Configuration B {bs['model']} accuracy**")
        html = ""
        for text, acc, n in (("Stable-label participants", bs["stable_acc"], bs["n_stable"]),
                             ("Participants with borderline feet", bs["borderline_acc"], bs["n_borderline"])):
            html += (f"<div class='dist-row'><span>{text}</span><b>{acc:.1%}</b></div>"
                     f"<div class='dist-track'><div class='dist-fill' style='width:{acc * 100:.1f}%;background:#486581'></div></div>"
                     f"<div class='dist-note'>n = {n}</div>")
        st.markdown(html, unsafe_allow_html=True)
        heel, toes = s["toward_heel"], s["toward_toes"]
        part = f"{heel:.1%}" if round(heel, 3) == round(toes, 3) else f"{heel:.1%} (towards the heel) and {toes:.1%} (towards the toes)"
        st.caption("Label stability was assessed by shifting the toe-cut position approximately 8 mm towards the heel and towards the toes. "
                   f"{part} of participants kept their class in each direction. This assessment evaluates segmentation sensitivity "
                   "rather than clinical diagnostic validity.")


def _estimation_block():
    ev = db.load_evaluation()
    st.write("The **Reference Arch Index** was calculated from each foot's footprint (flat above 0.26, high below 0.21) and is the reference standard. "
             "This exploratory analysis tests whether the **FreeStep midfoot load** from the walking pass can estimate it. It is separate from "
             "the Random Forest three-class classification.")
    if not has_data() or not has_labels():
        st.info("Needs the participants and labels tables in the database.")
        return
    chk = build_check(stamp(), stamp())
    if chk is None:
        st.info("The labels table needs the columns L_arch_index, L_class, R_arch_index and R_class.")
        return
    feet = chk["feet"]
    rho = feet["mid"].corr(feet["ai"], method="spearman")
    flat = feet["fair_class"] == "flat"
    ok = feet["est_class"] == feet["fair_class"]
    agree = f"{ok.mean() * 100:.0f}%"
    acc_main = f"{ev['configs']['B'][ev['best']['B']]['mean']['accuracy'] * 100:.1f}%" if ev else "-"
    st.markdown("| | Primary model evaluation | Supplementary analysis |\n|---|---|---|\n"
                f"| Unit analysed | {len(feet) // 2} participants | {len(feet)} feet |\n"
                "| Classes | Normal, Unilateral, Bilateral | High Arch, Normal Arch, Flat Foot |\n"
                "| Method | Walking-pressure and demographic features | Midfoot load-based estimation |\n"
                f"| Headline result | Random Forest accuracy: {acc_main} | Foot-level agreement: approximately {agree} |\n"
                "| Status | Main research experiment | Supplementary exploratory analysis |")
    st.caption("These are two different experiments, so the two percentages must not be compared with each other. "
               "In this analysis both feet of a participant are always left out together when the estimate is made.")
    c = st.columns(4)
    c[0].metric("Labelled Feet", len(feet))
    c[1].metric("Spearman's Rank Correlation", f"{rho:.2f}", help="1 = perfect, 0 = none. Midfoot load vs the Reference Arch Index")
    c[2].metric("Binary Flat Foot Detection (AUC)", f"{rank_auc(feet['mid'], flat):.2f}",
                help="1.0 perfect, 0.5 guessing. How well midfoot load separates flat feet from the rest")
    c[3].metric("Foot-Level Arch Type Agreement", agree,
                help="Estimated Arch Type (high / normal / flat) equals the Reference Arch Type. Each person is predicted from the other people only")

    st.markdown("**Relationship Between Midfoot Load and Arch Index**")
    cmap = {"Flat Foot": "#d1495b", "Normal Arch": "#2b6cb0", "High Arch": "#dd9f20"}
    plot = feet.assign(fair_class=feet["fair_class"].map(arch_type))
    fig = px.scatter(plot, x="mid", y="ai", color="fair_class", color_discrete_map=cmap,
                     hover_data=["participant_id", "Foot", "borderline"],
                     labels={"mid": "Midfoot Load (%)", "ai": "Reference Arch Index", "fair_class": "Reference Arch Type",
                             "participant_id": "Participant ID", "Foot": "Foot Side", "borderline": "Borderline Status"})
    xs = np.array([feet["mid"].min(), feet["mid"].max()])
    fig.add_trace(go.Scatter(x=xs, y=chk["slope"] * xs + chk["intercept"], mode="lines", name="Fitted Regression Line",
                             line=dict(color="#52606d", dash="dash")))
    for y in (HIGH_AI, FLAT_AI):
        fig.add_hline(y=y, line_color="#cbd2d9", line_width=1)
    fig.update_layout(height=420, margin=dict(l=0, r=0, t=20, b=0), legend_title=None)
    st.plotly_chart(fig, key="check-scatter")

    order = ["high", "normal", "flat"]
    tab = pd.crosstab(feet["fair_class"], feet["est_class"]).reindex(index=order, columns=order, fill_value=0)
    tab.index = [arch_type(i) for i in tab.index]
    tab.columns = [f"Estimated: {arch_type(i)}" for i in tab.columns]
    tab.index.name = "Reference Arch Type"
    st.markdown("**Foot-Level Arch Type Confusion Matrix**")
    st.dataframe(tab, width="stretch")
    st.caption(f"{int(ok.sum())} of {len(feet)} foot-level estimates agree with their reference arch types.")
    miss = feet[~ok].copy()
    miss["Borderline"] = miss["borderline"]
    miss["fair_class"] = miss["fair_class"].map(arch_type)
    miss["est_class"] = miss["est_class"].map(arch_type)
    if st.toggle(f"Show Disagreement Records ({len(miss)} Feet)", key="show_disagree"):
        st.caption("Detailed comparison of reference and estimated arch types.")
        st.dataframe(miss[["participant_id", "Foot", "fair_class", "est_class", "ai", "est_ai", "Borderline"]].rename(columns={
            "participant_id": "Participant ID", "Foot": "Foot Side", "fair_class": "Reference Arch Type", "est_class": "Estimated Arch Type",
            "ai": "Reference Arch Index", "est_ai": "Estimated Arch Index", "Borderline": "Borderline Status"}).round(3), hide_index=True)
    st.markdown("**Analysis Limitations**")
    st.caption("The analysis uses 52 participants and one midfoot value per foot. The estimate is exploratory and is not a diagnosis. "
               "The footprint-derived Arch Index remains the reference.")


def page_check():
    if not require_role("admin"):
        return
    st.title("Model Evaluation")
    st.caption("Performance assessment of machine learning models for three-class flat foot classification.")
    _supervised_block()
    with st.expander("Supplementary Arch Index Estimation Analysis"):
        _estimation_block()
    with st.expander("Model Training and Evaluation Controls"):
        st.warning("Retraining takes about 3 minutes and replaces the saved evaluation results shown in this application. "
                   "Avoid retraining unnecessarily, for example just before a presentation.")
        sure = st.checkbox("I understand that the saved evaluation results will be replaced", key="retrain_ok")
        if st.button("Retrain and Evaluate Models", disabled=not sure):
            st.session_state["retrain_ok"] = False
            _run_training()

CHECK_ON = ("<svg width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='#1a7f37' stroke-width='2' stroke-linecap='round'>"
            "<circle cx='12' cy='12' r='9'/><path d='M8 12.5l3 3 5-6'/></svg>")
CHECK_OFF = ("<svg width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='#9aa5b1' stroke-width='2'>"
             "<circle cx='12' cy='12' r='9'/></svg>")
REQUIRED = (("L", "Left Foot Walking Trial", "[ID]_L_T[number].csv"),
            ("R", "Right Foot Walking Trial", "[ID]_R_T[number].csv"),
            ("S", "Standing Scan (Both Feet)", "[ID]_Static.csv"))


def page_upload():
    if not require_role("admin"):
        return
    st.title("Data Upload")
    st.caption("Upload and process participant biomechanical data.")

    parsed, problems = {}, []
    with st.container(border=True):
        card_title("Upload Participant Data")
        st.write("Upload the three required CSV files exported from FreeStep for a single participant.")
        slot = st.empty()  # the checklist is filled in below, once we know which files were chosen
        files = st.file_uploader("Participant CSV Files", type="csv", accept_multiple_files=True, label_visibility="collapsed")
        for f in files or []:
            m = F.FNAME.match(f.name)
            if not m:
                problems.append(f"'{f.name}' does not look like a participant file (expected names like 10_L_T7.csv).")
                continue
            kind = "S" if m.group(4) else m.group(2).upper()
            parsed.setdefault(kind, []).append((int(m.group(1)), f))
        rows = ""
        for kind, label, pattern in REQUIRED:
            got = parsed.get(kind, [])
            rows += (f"<div class='req-row'><div><b>{label}</b><br><span>{got[0][1].name if got else pattern}</span></div>"
                     f"{CHECK_ON if len(got) == 1 else CHECK_OFF}</div>")
        slot.markdown(f"<div class='req-box'><div class='req-title'>Required files</div>{rows}</div>", unsafe_allow_html=True)

        ids = {pid for lst in parsed.values() for pid, _ in lst}
        if len(ids) > 1:
            problems.append(f"These files belong to different participants ({sorted(ids)}). Upload one participant at a time.")
        for kind, label, _ in REQUIRED:
            if len(parsed.get(kind, [])) > 1:
                problems.append(f"Need exactly one {label} file, found {len(parsed[kind])}.")
        for p in problems:
            st.error(p)
        ready = bool(files) and not problems and all(len(parsed.get(k, [])) == 1 for k, _, _ in REQUIRED)
        if files and not problems and not ready:
            st.caption("Waiting for the remaining files.")
        if ready:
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
            st.success(f"Data extraction completed successfully for Participant {pid}.")
    if not ready:
        return

    row, maps = st.session_state["upload_row"], st.session_state["upload_maps"]
    render_report(row, load_cohort(), None, maps, key="upload", tl=st.session_state.get("upload_tl"))

    coh_now = db.read_table("participants")
    exists = coh_now is not None and pid in coh_now["participant_id"].values
    with st.container(border=True):
        card_title("Cohort Database Management")
        if exists:
            st.warning(f"**Existing Participant Record**\n\nParticipant {pid} already exists in the cohort database. "
                       "Updating this record will replace the existing extracted participant data.")
            sure = st.checkbox("I confirm that I want to update the existing participant record.", key=f"upd_ok_{pid}")
            go = st.button("Update Participant Record", type="primary", disabled=not sure)
        else:
            st.info(f"Participant {pid} is not in the cohort database yet. Adding the record includes this participant in the cohort.")
            go = st.button("Add Participant to Cohort", type="primary")
        if go:
            n = db.replace_participant(row, st.session_state.get("upload_tl"))
            st.cache_data.clear()
            st.success(f"Saved. The database now has {n} participants. A new participant has no arch index label until its Reference Arch Index is added.")


def page_report():
    if not require_role("admin"):
        return
    st.title("Participant Report")
    df = load_cohort()
    if df is None:
        st.info("No participants.csv yet. Build it from the Cohort dashboard page.")
        return
    ids = df["participant_id"].astype(int).tolist()
    if st.session_state.get("report_pid") not in ids:
        st.session_state["report_pid"] = ids[0]
    pid = st.selectbox("Select Participant", ids, key="report_pid", format_func=lambda i: f"Participant {i}")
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

def _set_page(n: int):
    st.session_state["admin_pg"] = n


def _show_date(v) -> str:
    """6/29/2026 (as stored) -> 29/6/2026."""
    d = pd.to_datetime(v, format="%m/%d/%Y", errors="coerce")
    return f"{d.day}/{d.month}/{d.year}" if pd.notna(d) else str(v)

OV_ICONS = (   
    "<circle cx='9' cy='8' r='3'/><path d='M3 19c0-3.3 2.7-5 6-5s6 1.7 6 5'/><circle cx='17' cy='9' r='2.3'/><path d='M16.5 14.2c2.6.2 4.5 1.7 4.5 4.3'/>",
    "<rect x='6' y='4' width='12' height='17' rx='2'/><path d='M9 4h6v2H9z'/><path d='M9.5 13l2 2 3.5-4'/>",
    "<path d='M4 20V10M10 20V4M16 20v-8M21 20H3'/>")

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

        cards = (("Total Participants", str(len(df)), OV_ICONS[0], None),
             ("Records Flagged for Review", str(int(df["needs_review"].sum())), OV_ICONS[1], "Participants with a warning on their recording"),
             ("Cross-Validated Accuracy", f"{res['mean']['accuracy'] * 100:.1f}%" if res else "-", OV_ICONS[2],
              "Random Forest, walking-pressure and demographic features, nested cross-validation"))
    for col, (label, value, icon, tip) in zip(st.columns(3), cards):
        with col.container(border=True, height=150):
            st.markdown(f"<div class='ov-stat'><svg width='22' height='22' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='1.7' "
                        f"stroke-linecap='round' stroke-linejoin='round'>{icon}</svg><div class='ov-l' title='{tip or ''}'>{label}</div>"
                        f"<div class='ov-n'>{value}</div></div>", unsafe_allow_html=True)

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
                       "The Normal class includes participants with no flat foot, including those with high arches.")
    with b.container(border=True, height=420):
        card_title("Model Performance")
        if res is None:
            st.info("The models have not been trained yet. Open Model Evaluation to train them.")
        else:
            acc = float(res["mean"]["accuracy"])
            fig = go.Figure(go.Pie(values=[acc, 1 - acc], hole=0.72, sort=False, direction="clockwise", marker=dict(colors=["#486581", "#e4e7eb"]),
                                   textinfo="none", hoverinfo="skip", showlegend=False))
            fig.update_layout(height=170, margin=dict(l=0, r=0, t=0, b=0),
                              annotations=[dict(text=f"<b>{acc * 100:.1f}%</b>", x=0.5, y=0.5, showarrow=False, font=dict(size=22))])
            st.plotly_chart(fig, key="admin-acc")
            st.markdown("<div class='acc-label'>Cross-Validated Accuracy</div>", unsafe_allow_html=True)
            st.divider()
            st.markdown(f"<div class='dist-row'><span>Macro F1-score</span><b>{res['mean']['f1']:.3f}</b></div>"
                        f"<div class='dist-row'><span>Unilateral recall</span><b>{res['per_class']['Unilateral']['recall']:.3f}</b></div>",
                        unsafe_allow_html=True)
            st.caption("Random Forest classification using walking-pressure and demographic features, "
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
            foot = st.columns([12, 0.7, 1, 0.7], gap="small", vertical_alignment="center")
        foot[0].caption(f"{len(out)} participants")
        foot[1].button(":material/chevron_left:", key="pg_prev", disabled=pg <= 1, on_click=_set_page, args=(pg - 1,), help="Previous page")
        foot[2].markdown(f"<div style='text-align:center;white-space:nowrap'>{pg} of {pages}</div>", unsafe_allow_html=True)
        foot[3].button(":material/chevron_right:", key="pg_next", disabled=pg >= pages, on_click=_set_page, args=(pg + 1,), help="Next page")