"""Design: reusable pieces of screen (cards, charts, the participant report). Nothing is calculated here."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from backend.analysis import ai_class, build_check, estimate_ai, plain_words
from backend.data import explain_flags, get_timeline, has_data, stamp
from config import LEFT_COLOR, RIGHT_COLOR, ZONE_COLORS

def cap(v):
    """Makes the first letter of a text capital ("normal" -> "Normal"). Anything else is returned unchanged."""
    return v[:1].upper() + v[1:] if isinstance(v, str) else v


def tidy_name(c) -> str:
    """Turns a column name like L_arch_index into "Left arch index"."""
    c = str(c)
    if c.startswith("L_"):
        c = "Left " + c[2:]
    elif c.startswith("R_"):
        c = "Right " + c[2:]
    return cap(c.replace("_", " "))


def tidy(df: pd.DataFrame) -> pd.DataFrame:
    """Makes a table readable on screen: capital letters in the headings and in the text values."""
    out = df.copy()
    out.columns = [tidy_name(c) for c in out.columns]
    for c in out.columns:
        if out[c].dtype == object:
            out[c] = out[c].map(cap)
    return out

def show_maps(maps: dict, key: str):
    st.caption("Pressure at its peak during the step, as % of that file's own maximum. Toes at the top, heel at the bottom.")
    cols = st.columns(len(maps))
    for i, (title, arr) in enumerate(maps.items()):
        fig = px.imshow(arr, color_continuous_scale="Viridis", zmin=0, zmax=100, aspect="equal")
        fig.update_xaxes(visible=False)
        fig.update_yaxes(visible=False)
        fig.update_layout(title=dict(text=title, font=dict(size=14)), margin=dict(l=0, r=0, t=40, b=0),
                          coloraxis_colorbar=dict(title="% of peak", thickness=10), height=420)
        cols[i].plotly_chart(fig, key=f"{key}-map-{i}")


def load_split_chart(row: dict, key: str):
    data = []
    for side, label in (("L", "Left foot"), ("R", "Right foot")):
        for z, zl in (("forefoot", "Front of foot"), ("midfoot", "Middle of foot (arch)"), ("rearfoot", "Heel")):
            v = row.get(f"{side}_{z}_load_pct")
            if v is not None and not pd.isna(v):
                data.append({"Foot": label, "Part": zl, "Share of load (%)": float(v)})
    if not data:
        return
    fig = px.bar(pd.DataFrame(data), x="Share of load (%)", y="Foot", color="Part", orientation="h",
                 color_discrete_map=ZONE_COLORS, text=pd.DataFrame(data)["Share of load (%)"].round(1),
                 category_orders={"Part": list(ZONE_COLORS), "Foot": ["Left foot", "Right foot"]})
    fig.update_layout(height=230, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=-0.35, title=None),
                      xaxis=dict(range=[0, 100]), yaxis_title=None)
    fig.update_traces(textposition="inside", textfont_color="white")
    st.plotly_chart(fig, key=f"{key}-split")


def render_report(row: dict, cohort: pd.DataFrame | None, labels_row: pd.Series | None, maps: dict | None, key: str, tl=None):
    pid = int(row["participant_id"])
    sex = row.get("sex") if not pd.isna(row.get("sex", np.nan)) else "sex not recorded"
    st.subheader(f"Participant {pid}")
    st.caption(f"{sex}, {row.get('age_years', '?')} years, {row.get('height_cm', '?'):.0f} cm, "
               f"{row.get('weight_kg', '?'):.1f} kg, BMI {row.get('bmi', '?')}")

    if labels_row is not None:
        st.markdown("**Clinical result (from the arch index table)**")
        show = labels_row.drop(labels=["participant_id"], errors="ignore")
        table = show.fillna("").astype(str).to_frame("Value")
        table.index = [tidy_name(i) for i in table.index]
        table["Value"] = table["Value"].map(cap)
        st.dataframe(table, width="stretch")
        model = build_check(stamp(), stamp()) if has_data() else None
        if model is not None:
            parts = []
            for side, name in (("L", "Left"), ("R", "Right")):
                mid = row.get(f"{side}_midfoot_load_pct")
                if mid is not None and not pd.isna(mid):
                    est = estimate_ai(model, mid)
                    parts.append(f"{name} foot: estimated arch index {est:.2f} ({ai_class(est)})")
            if parts:
                st.caption("Estimate from the walking midfoot load, for comparison: " + "; ".join(parts) + ".")

    st.markdown("#### In plain words")
    for line in plain_words(row, cohort):
        st.markdown(line)

    st.markdown("#### Where the load goes")
    load_split_chart(row, key)

    if maps:
        st.markdown("#### Pressure maps")
        show_maps(maps, key)

    if tl is None and key == "report":
        tl = get_timeline(pid)
    if tl is not None and len(tl):
        st.markdown("#### Pressure over time")
        timeline_chart(tl, f"{key}-tl")

    st.markdown("#### Quality of the recording")
    c1, c2 = st.columns(2)
    for col, side, name in ((c1, "L", "Left"), (c2, "R", "Right")):
        ms = row.get(f"{side}_stance_ms")
        if ms is not None and not pd.isna(ms):
            note = " (unusually long, the person may have paused on the plate)" if ms > 1300 else ""
            col.metric(f"{name} foot on the plate", f"{ms:.0f} ms", help="Typical walking step: roughly 600 to 1100 ms")
            if note:
                col.caption(note)
    items = explain_flags(row.get("flags", ""))
    if not items:
        st.success("No warnings for this participant.")
    for sev, txt in items:
        (st.info if sev == "info" else st.warning)(txt)


def go_report(pid: int):
    st.session_state["page"] = "Reports"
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


def timeline_chart(tl: pd.DataFrame, key: str, height: int = 260):
    fig = go.Figure()
    for side, name, color in (("L", "Left foot", LEFT_COLOR), ("R", "Right foot", RIGHT_COLOR)):
        t = tl[tl["side"] == side]
        if len(t):
            fig.add_trace(go.Scatter(x=t["t_ms"], y=t["load_pct"], name=name, mode="lines", line=dict(color=color, width=2.5, shape="spline")))
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=-0.3, title=None),
                      xaxis_title="Time since the foot landed (ms)", yaxis_title="Pressure (% of peak)", yaxis=dict(range=[0, 105]))
    st.plotly_chart(fig, key=key)
