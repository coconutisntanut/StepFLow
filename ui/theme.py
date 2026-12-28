"""Light / dark mode. Dark mode is CSS on top of the normal look, and the charts switch to Plotly's dark template."""
from __future__ import annotations

import streamlit as st

LIGHT = dict(text="#172746", axis="#64748b", grid="#e2e8f0")
DARK = dict(bg="#081427", side="#061022", panel="#0d1b34", panel2="#14264a", border="rgba(255,255,255,0.08)", text="#e2e8f0", muted="#aab6cc", accent="#6d87ff",
            grid="#30394c", axis="#aab6cc")


def is_dark() -> bool:
    return bool(st.session_state.get("dark", False))


def dark_css() -> str:
    d = DARK
    return f"""<style>
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], .stMainBlockContainer {{background:{d['bg']} !important; color:{d['text']} !important;}}
[data-testid="stHeader"] {{background:transparent !important;}}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp h6, .stApp p, .stApp li, .stApp label, .stApp strong,
.stApp [data-testid="stMarkdownContainer"], .stApp [data-testid="stMetricValue"], .stApp [data-testid="stWidgetLabel"] p {{color:{d['text']} !important;}}
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stMetricLabel"] p, .stApp small {{color:{d['muted']} !important;}}
section[data-testid="stSidebar"] {{background:{d['side']} !important; border-right:1px solid {d['border']} !important;}}
section[data-testid="stSidebar"] .stButton > button[kind="secondary"] {{color:#c4cbe6 !important;}}
section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {{background:#1d2644 !important; color:#fff !important;}}
section[data-testid="stSidebar"] .stButton > button[kind="primary"] {{background:#232d52 !important; color:#fff !important;}}
section[data-testid="stSidebar"] .stButton > button p {{color:inherit !important;}}
.sf-label {{color:{d['muted']} !important;}}
.sf-name {{color:{d['text']} !important;}}
div[data-testid="stVerticalBlockBorderWrapper"] {{background:{d['panel']} !important; border:1px solid {d['border']} !important; border-radius:16px !important; box-shadow:0 6px 18px rgba(0,0,0,0.28) !important;}}
.card-title {{color:{d['muted']} !important;}} .big-result {{color:{d['text']} !important;}}
div[data-baseweb="input"], div[data-baseweb="base-input"], div[data-baseweb="select"] > div, div[data-baseweb="textarea"], [data-testid="stNumberInputContainer"] {{background:{d['panel2']} !important; border-color:{d['border']} !important; color:{d['text']} !important;}}
input, textarea {{color:{d['text']} !important; -webkit-text-fill-color:{d['text']} !important;}}
[data-baseweb="popover"] ul, [data-baseweb="menu"], [data-baseweb="popover"] > div {{background:{d['panel2']} !important; color:{d['text']} !important;}}
[data-baseweb="popover"] li:hover {{background:#242f55 !important;}}
[data-testid="stExpander"], [data-testid="stExpander"] details {{background:{d['panel']} !important; border-color:{d['border']} !important;}}
[data-testid="stExpander"] summary p {{color:{d['text']} !important;}}
[data-testid="stFileUploaderDropzone"] {{background:{d['panel2']} !important; border-color:{d['border']} !important;}}
[data-testid="stFileUploaderDropzone"] * {{color:{d['muted']} !important;}}
[data-testid="stAlert"] {{background:rgba(109,135,255,.14) !important; color:{d['text']} !important;}}
[data-testid="stAlert"] * {{color:{d['text']} !important;}}
.stButton > button[kind="secondary"], div[data-testid="stDownloadButton"] button {{background:{d['panel2']} !important; border:1px solid {d['border']} !important; color:{d['text']} !important;}}
.stButton > button[kind="primary"] {{background:#3550e0 !important; color:#fff !important;}}
[data-testid="stDataFrame"] {{filter:invert(.92) hue-rotate(180deg);}}
section[data-testid="stSidebar"] .st-key-sb_bottom {{background:{d['side']} !important; border-top-color:{d['border']} !important;}}
section[data-testid="stSidebar"] .stButton > button[kind="secondary"] {{background:transparent !important; border:none !important;}}
section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {{background:#1d2644 !important;}}
section[data-testid="stSidebar"] .stButton > button[kind="primary"] {{border:none !important;}}
div[data-baseweb="input"] input, div[data-baseweb="base-input"], div[data-baseweb="base-input"] input, [data-testid="stTextInput"] input {{background:{d['panel2']} !important; color:{d['text']} !important;}}
input::placeholder {{color:{d['muted']} !important; -webkit-text-fill-color:{d['muted']} !important;}}
[data-testid="stAlertContainer"], [data-testid="stAlert"] > div {{background:rgba(109,135,255,.16) !important; color:{d['text']} !important;}}
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary:hover {{background:{d['panel']} !important; color:{d['text']} !important;}}
[data-testid="stExpander"] summary * {{color:{d['text']} !important;}}
[data-testid="stFileUploader"] button, [data-testid="stBaseButton-secondary"] {{background:{d['panel']} !important; color:{d['text']} !important; border:1px solid {d['border']} !important;}}
[data-testid="stFileUploader"] button * {{color:{d['text']} !important;}}
[data-baseweb="select"] > div, [data-baseweb="select"] > div > div:not([data-baseweb="tag"]) {{background-color:{d['panel2']} !important;}}
hr {{border-color:{d['border']} !important;}}
[data-testid="stDialog"] [role="dialog"] {{background:{d['panel']} !important; border:1px solid {d['border']} !important; color:{d['text']} !important;}}
[data-testid="stDialog"] [role="dialog"] * {{color:{d['text']};}}
[data-testid="stDialog"] .so-icon svg {{stroke:{d['text']};}}
code {{background:{d['panel2']} !important; color:#9db4ff !important;}}
</style>"""


def patch_plotly() -> None:
    """Makes every chart follow the current mode without touching each chart's code.

    The app calls st.plotly_chart, which Streamlit binds when it is imported, so the function itself is replaced here
    (patching the DeltaGenerator method alone does not reach it)."""
    if getattr(st.plotly_chart, "_sf_themed", False):
        return
    orig = st.plotly_chart

    def themed(fig, *args, **kwargs):
        if is_dark():
            fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              font_color=DARK["text"], legend_font_color=DARK["text"])
            fig.update_xaxes(gridcolor=DARK["grid"], zerolinecolor=DARK["grid"], linecolor=DARK["grid"],
                             tickfont_color=DARK["axis"], title_font_color=DARK["axis"])
            fig.update_yaxes(gridcolor=DARK["grid"], zerolinecolor=DARK["grid"], linecolor=DARK["grid"],
                             tickfont_color=DARK["axis"], title_font_color=DARK["axis"])
            kwargs.setdefault("theme", None)
        else:   # light mode keeps Streamlit's look; only the text and grid colours are set to the app palette
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color=LIGHT["text"])
            fig.update_xaxes(gridcolor=LIGHT["grid"], tickfont_color=LIGHT["axis"], title_font_color=LIGHT["axis"])
            fig.update_yaxes(gridcolor=LIGHT["grid"], tickfont_color=LIGHT["axis"], title_font_color=LIGHT["axis"])
        return orig(fig, *args, **kwargs)

    themed._sf_themed = True
    st.plotly_chart = themed