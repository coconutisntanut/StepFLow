"""Design: reusable pieces of screen (cards, charts, the participant report). Nothing is calculated here."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from backend.analysis import build_check, estimate_ai
from backend.data import explain_flags, get_timeline, has_data, stamp
from config import LEFT_COLOR, RIGHT_COLOR, ZONE_COLORS

CLASS_LABELS = {
    "normal": "Normal",
    "unilateral flat (L)": "Left Unilateral Flat Foot",
    "unilateral flat (R)": "Right Unilateral Flat Foot",
    "bilateral flat": "Bilateral Flat Foot",
    "bilateral high": "Bilateral High Arch",
    "unilateral high (L)": "Left Unilateral High Arch",
    "unilateral high (R)": "Right Unilateral High Arch",
}

COLUMN_LABELS = {"participant_class": "Arch Index-Based Classification", "any_borderline": "Borderline Arch Index"}
for _s, _side in (("L", "Left"), ("R", "Right")):
    COLUMN_LABELS.update({
        f"{_s}_arch_index": f"{_side} Arch Index",
        f"{_s}_class": f"{_side} Arch Type",
        f"{_s}_borderline": f"{_side} Borderline Status",
        f"{_s}_cut_toward_heel": f"{_side} AI (Heelward Toe Cut)",
        f"{_s}_cut_toward_toes": f"{_side} AI (Toeward Toe Cut)",
        f"{_s}_file": f"{_side} Foot File",
    })


def cap(v):
    """Makes the first letter of a text capital ("normal" -> "Normal"). Anything else is returned unchanged."""
    return v[:1].upper() + v[1:] if isinstance(v, str) else v


def class_label(v):
    """The Arch Index-based class in words an administrator reads ("unilateral flat (L)" -> "Left Unilateral Flat Foot")."""
    return CLASS_LABELS.get(v, cap(v)) if isinstance(v, str) else v

ARCH_TYPE = {"flat": "Flat Foot", "normal": "Normal Arch", "high": "High Arch"}
AI_COLS = {f"{s}_{k}" for s in "LR" for k in ("arch_index", "cut_toward_heel", "cut_toward_toes")}

def arch_type(v):
    """One foot's Arch Index type in words ("flat" -> "Flat Foot")."""
    return ARCH_TYPE.get(v, cap(v)) if isinstance(v, str) else v

def ai3(v):
    """Shows an Arch Index value with three decimals (0.24 -> "0.240"). Only the text on screen changes."""
    try:
        return f"{float(v):.3f}"
    except (TypeError, ValueError):
        return v
    
def tidy_name(c) -> str:
    """Turns a column name like L_arch_index into "Left Arch Index"."""
    if c in COLUMN_LABELS:
        return COLUMN_LABELS[c]
    c = str(c)
    if c.startswith("L_"):
        c = "Left " + c[2:]
    elif c.startswith("R_"):
        c = "Right " + c[2:]
    return cap(c.replace("_", " "))


def tidy(df: pd.DataFrame) -> pd.DataFrame:
    """Makes a table readable on screen: clear headings and capital letters in the text values."""
    out = df.copy()
    if "participant_class" in out.columns:
        out["participant_class"] = out["participant_class"].map(class_label)
    for c in ("L_class", "R_class"):
        if c in out.columns:
            out[c] = out[c].map(arch_type)
    for c in AI_COLS & set(out.columns):
        out[c] = out[c].map(lambda v: "" if v == "" or pd.isna(v) else ai3(v))
    out.columns = [tidy_name(c) for c in out.columns]
    for c in out.columns:
        if out[c].dtype == object:
            out[c] = out[c].map(cap)
    return out

PLAIN_MAPS_NOTE = ("These maps show where pressure is concentrated under your feet during walking and standing. Brighter colours represent "
                   "higher pressure relative to each recording. As each map uses its own pressure scale, colours should not be directly "
                   "compared between recordings.")


def show_maps(maps: dict, key: str, plain: bool = False):
    if plain:   # wording for participants
        st.caption(PLAIN_MAPS_NOTE)
    else:
        st.caption("Pressure values are normalised to the maximum recorded pressure within each respective trial. "
                   "The toes are oriented at the top and the heel at the bottom. As each map is normalised independently, "
                   "colour intensities should not be interpreted as direct comparisons of absolute pressure between trials.")
    cols = st.columns(len(maps))
    for i, (title, arr) in enumerate(maps.items()):
        fig = px.imshow(arr, color_continuous_scale="Viridis", zmin=0, zmax=100, aspect="equal")
        fig.update_xaxes(visible=False)
        fig.update_yaxes(visible=False)
        fig.update_layout(title=dict(text=title, font=dict(size=14), x=0, xanchor="left"), margin=dict(l=0, r=0, t=40, b=0),
                          coloraxis_colorbar=dict(title="Relative Pressure (%)", thickness=10, len=0.85),
                          height=420)
        with cols[i]:  
            st.plotly_chart(fig, key=f"{key}-map-{i}")


def load_split_chart(row: dict, key: str, plain: bool = False):
    names = ("Front of Foot", "Arch Area", "Heel") if plain else ("Forefoot", "Midfoot", "Rearfoot")   # plain = wording for participants
    colors = dict(zip(names, ZONE_COLORS.values()))
    data = []
    for side, label in (("L", "Left Foot"), ("R", "Right Foot")):
        for z, zl in zip(("forefoot", "midfoot", "rearfoot"), names):
            v = row.get(f"{side}_{z}_load_pct")
            if v is not None and not pd.isna(v):
                data.append({"Foot": label, "Part": zl, "Regional Load (%)": float(v)})
    if not data:
        return
    fig = px.bar(pd.DataFrame(data), x="Regional Load (%)", y="Foot", color="Part", orientation="h",
                 color_discrete_map=colors, text=pd.DataFrame(data)["Regional Load (%)"].round(1).astype(str) + "%",
                 category_orders={"Part": list(names), "Foot": ["Left Foot", "Right Foot"]})
    fig.update_layout(height=230, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=-0.35, title=None),
                      xaxis=dict(range=[0, 100]), yaxis_title=None)
    fig.update_traces(textposition="inside", textfont_color="white")
    st.plotly_chart(fig, key=f"{key}-split")


PERSON_ICON = ("<svg width='26' height='26' viewBox='0 0 24 24' fill='none' stroke='#152c70' stroke-width='1.8' stroke-linecap='round'>"
               "<circle cx='12' cy='8' r='3.5'/><path d='M5 20c0-4 3-6 7-6s7 2 7 6'/></svg>")
TYPE_COLORS = {"normal": "#1a7f37", "flat": "#c0392b", "high": "#b7791f"}


def _val(v, fmt: str, unit: str = "") -> str:
    return "Not recorded" if v is None or pd.isna(v) else format(float(v), fmt) + unit


def profile_card(row: dict, pid: int):
    sex = row.get("sex")
    sex = "Not recorded" if sex is None or pd.isna(sex) else cap(str(sex))
    items = [("Sex", sex), ("Age", _val(row.get("age_years"), ".1f", " yrs")), ("Height", _val(row.get("height_cm"), ".0f", " cm")),
             ("Weight", _val(row.get("weight_kg"), ".1f", " kg")), ("BMI", _val(row.get("bmi"), ".1f"))]
    grid = "".join(f"<div><span>{k}</span><b>{v}</b></div>" for k, v in items)
    with st.container(border=True):
        st.markdown(f"<div class='prof-head'><div class='prof-avatar'>{PERSON_ICON}</div>"
                    f"<div><div class='prof-name'>Participant {pid}</div><div class='prof-sub'>Participant Profile</div></div></div>"
                    f"<div class='prof-grid'>{grid}</div>", unsafe_allow_html=True)


def arch_card(row: dict, labels_row: pd.Series):
    with st.container(border=True):
        card_title("Arch Index Assessment")
        st.markdown(f"<div class='arch-label'>Arch Index-Based Classification</div>"
                    f"<div class='arch-class'>{class_label(labels_row.get('participant_class'))}</div>", unsafe_allow_html=True)
        cols = st.columns(2)
        for col, side, name in ((cols[0], "L", "Left Foot"), (cols[1], "R", "Right Foot")):
            ai, kind = labels_row.get(f"{side}_arch_index"), labels_row.get(f"{side}_class")
            border = str(labels_row.get(f"{side}_borderline")).lower() == "yes"
            col.markdown(f"<div class='arch-foot'><div class='arch-foot-name'>{name}</div><div class='arch-label'>Arch Index</div>"
                         f"<div class='arch-value'>{_val(ai, '.3f')}</div>"
                         f"<div class='arch-type' style='color:{TYPE_COLORS.get(kind, '#52606d')}'>{arch_type(kind)}</div>"
                         f"<div class='arch-label'>{'Borderline classification' if border else 'No borderline classification'}</div></div>",
                         unsafe_allow_html=True)
        with st.expander("Detailed Arch Index and Sensitivity Analysis"):
            show = labels_row.drop(labels=["participant_id"], errors="ignore")
            table = show.fillna("").astype(str).to_frame("Value")
            table.index = [tidy_name(i) for i in table.index]
            table["Value"] = [class_label(v) if k == "participant_class" else arch_type(v) if k in ("L_class", "R_class")
                              else ai3(v) if k in AI_COLS and v != "" else cap(v) for k, v in zip(show.index, table["Value"])]
            st.dataframe(table, width="stretch")
            model = build_check(stamp(), stamp()) if has_data() else None
            if model is not None:
                parts = []
                for side, name in (("L", "Left"), ("R", "Right")):
                    mid = row.get(f"{side}_midfoot_load_pct")
                    if mid is not None and not pd.isna(mid):
                        parts.append(f"{name} foot {estimate_ai(model, mid):.2f}")
                if parts:
                    st.caption("Exploratory estimate from walking midfoot load: " + ", ".join(parts) + ". This is not equivalent to the "
                               "footprint-derived Arch Index above and is not the Random Forest three-class classification.")


def interpretation_card(row: dict):
    with st.container(border=True):
        card_title("Biomechanical Interpretation")
        for side, name in (("L", "Left Foot"), ("R", "Right Foot")):
            fore, mid, rear = (row.get(f"{side}_{z}_load_pct") for z in ("forefoot", "midfoot", "rearfoot"))
            if mid is None or pd.isna(mid):
                continue
            st.markdown(f"**{name}**")
            st.write(f"{mid:.1f}% of the load passes through the midfoot, {fore:.1f}% through the forefoot and {rear:.1f}% through the rearfoot.")
        l, r = row.get("L_midfoot_load_pct"), row.get("R_midfoot_load_pct")
        if l is not None and r is not None and not (pd.isna(l) or pd.isna(r)):
            st.markdown("**Inter-limb Comparison**")
            gap = abs(l - r)
            if round(gap, 1) == 0:
                st.write("The left and right feet have the same midfoot load.")
            else:
                hi, lo = ("right", "left") if r > l else ("left", "right")
                st.write(f"The {hi} foot has a midfoot load that is {gap:.1f} percentage points higher than the {lo} foot.")
        st.caption("These findings describe plantar load distribution and do not constitute a clinical diagnosis.")


def show_flag(sev: str, txt: str):
    """Blue for information, yellow when review is needed, red for an invalid recording."""
    (st.info if sev == "info" else st.error if sev == "error" else st.warning)(txt)


def render_report(row: dict, cohort: pd.DataFrame | None, labels_row: pd.Series | None, maps: dict | None, key: str, tl=None):
    pid = int(row["participant_id"])
    profile_card(row, pid)
    if labels_row is not None:
        arch_card(row, labels_row)
    interpretation_card(row)

    with st.container(border=True):
        card_title("Regional Plantar Load Distribution")
        load_split_chart(row, key)

    with st.container(border=True):
        card_title("Plantar Pressure Maps")
        if maps:
            show_maps(maps, key)
        else:
            st.info("Pressure maps are shown when this participant's three raw CSV files (left walk, right walk and standing scan) "
                    "are in a data folder under this app.")

    if tl is None and key == "report":
        tl = get_timeline(pid)
    if tl is not None and len(tl):
        with st.container(border=True):
            card_title("Plantar Pressure Over Time")
            timeline_chart(tl, f"{key}-tl")
            st.caption("Total pressure on the foot in each frame, as a percentage of the frame with the highest total pressure.")

    with st.container(border=True):
        card_title("Recording Quality")
        c1, c2 = st.columns(2)
        for col, side, name in ((c1, "L", "Left"), (c2, "R", "Right")):
            ms = row.get(f"{side}_stance_ms")
            if ms is not None and not pd.isna(ms):
                col.metric(f"{name} Foot Stance Duration", f"{ms:.0f} ms", help="Typical walking step: roughly 600 to 1100 ms")
                if ms > 1300:
                    col.caption("Unusually long, the person may have paused on the plate.")
        items = explain_flags(row.get("flags", ""))
        if not items:
            st.success("No data quality issues flagged.")
        for sev, txt in items:
            show_flag(sev, txt)

def go_report(pid: int):
    st.session_state["page"] = "Participant Reports"
    st.session_state["report_pid"] = int(pid)

def card_title(text: str):
    st.markdown(f"<div class='card-title'>{text}</div>", unsafe_allow_html=True)

def severity_donut(level: int, label: str, key: str):
    fill = level / 3
    fig = go.Figure(go.Pie(values=[fill or 0.0001, 1 - fill or 0.0001], hole=0.72, sort=False, direction="clockwise",
                           marker=dict(colors=["#52606d", "#e4e7eb"]), textinfo="none", hoverinfo="skip", showlegend=False))
    fig.update_layout(height=190, margin=dict(l=0, r=0, t=0, b=0),
                      annotations=[dict(text=f"<b>{label}</b>", x=0.5, y=0.5, showarrow=False, font=dict(size=15))])
    st.plotly_chart(fig, key=key)

def timeline_chart(tl: pd.DataFrame, key: str, height: int = 260, plain: bool = False):
    fig = go.Figure()
    for side, name, color in (("L", "Left Foot", LEFT_COLOR), ("R", "Right Foot", RIGHT_COLOR)):
        t = tl[tl["side"] == side]
        if len(t):
            fig.add_trace(go.Scatter(x=t["t_ms"], y=t["load_pct"], name=name, mode="lines", line=dict(color=color, width=2.5, shape="spline")))
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=-0.3, title=None),
                      xaxis_title="Time Since Your Foot Touched the Ground (ms)" if plain else "Time Since Initial Contact (ms)",
                      yaxis_title="Normalised Pressure (% of Peak)", yaxis=dict(range=[0, 105]))
    st.plotly_chart(fig, key=key)
