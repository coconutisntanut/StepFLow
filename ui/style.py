from pathlib import Path

import streamlit as st
from config import NAVY

CSS_DIR = Path(__file__).parent / "css"

def _css(name: str) -> str:
    """Reads one CSS file from ui/css/ and wraps it in a style tag."""
    return "<style>\n" + (CSS_DIR / name).read_text(encoding="utf-8") + "\n</style>"

CSS = _css("app.css").replace("NAVY", NAVY)

ICON_USER = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23222' stroke-width='1.8' stroke-linecap='round'><circle cx='12' cy='8' r='3.6'/><path d='M5 20c0-4 3.2-6 7-6s7 2 7 6'/></svg>"
ICON_MAIL = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23222' stroke-width='1.8' stroke-linejoin='round'><rect x='3' y='5' width='18' height='14' rx='2'/><path d='M3.5 7l8.5 6 8.5-6'/></svg>"
ICON_LOCK = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23222' stroke-width='1.8' stroke-linecap='round'><circle cx='12' cy='12' r='9'/><path d='M12 16V9M9 12l3-3 3 3'/></svg>"
ICON_ID = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23222' stroke-width='1.8' stroke-linejoin='round'><rect x='3' y='5' width='18' height='14' rx='2'/><circle cx='9' cy='11' r='2'/><path d='M14 10h4M14 14h3M6 16c.6-1.5 1.6-2 3-2s2.4.5 3 2'/></svg>"

AUTH_CSS = _css("auth.css")

HIDE_SIDEBAR = ""

def _b64(path):
    import base64
    return base64.b64encode(Path(path).read_bytes()).decode()

def auth_css() -> str:
    from config import ROOT
    bg = "data:image/jpeg;base64," + _b64(ROOT / "assets" / "login_bg.jpg")
    return (AUTH_CSS.replace("__BG__", bg).replace("__U__", ICON_USER.replace("'", "%27") if False else ICON_USER)
            .replace("__M__", ICON_MAIL).replace("__L__", ICON_LOCK).replace("__I__", ICON_ID).replace("NAVY", NAVY))

def apply_style(logged_in: bool = True):
    from ui.theme import dark_css, is_dark
    st.markdown(CSS, unsafe_allow_html=True)
    if not logged_in:
        st.markdown(auth_css(), unsafe_allow_html=True)
    elif is_dark():
        st.markdown(dark_css(), unsafe_allow_html=True)
