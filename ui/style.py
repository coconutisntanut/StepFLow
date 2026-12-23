"""Design: the look of the app (colours of cards, text sizes). Change the CSS here and every page follows."""
import streamlit as st
from config import NAVY

CSS = """
<style>
.block-container {padding-top: 2rem;}
div[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 14px; background: #fafafa;}
.big-result {font-size: 1.7rem; font-weight: 650; line-height: 1.2; margin: .2rem 0 .6rem 0;}
.card-title {font-weight: 650; font-size: 0.95rem; color: #3e4c59; margin-bottom: .3rem;}
/* sidebar */
section[data-testid="stSidebar"] {background: #ffffff; border-right: 1px solid #eceef5;}
.sf-brand {display:flex; align-items:center; gap:.55rem; font-weight:750; font-size:1.25rem; color:NAVY; margin:.2rem 0 1.2rem 0;}
.sf-logo {width:30px; height:30px; border-radius:9px; background:linear-gradient(135deg,NAVY,#4f6bed); display:inline-block;}
.sf-label {font-size:.78rem; letter-spacing:.06em; text-transform:uppercase; color:#8b93a7; margin:.2rem 0 .4rem .3rem;}
.sf-user {display:flex; align-items:center; gap:.6rem; padding:.55rem .6rem; background:#f4f6fb; border-radius:12px; margin:1rem 0 .5rem 0;}
.sf-avatar {width:34px; height:34px; border-radius:50%; background:NAVY; color:#fff; display:flex; align-items:center; justify-content:center; font-weight:650;}
.sf-user small {color:#8b93a7; display:block; line-height:1.1;}
section[data-testid="stSidebar"] .stButton > button {justify-content:flex-start; width:100%; border:none; border-radius:10px; padding:.5rem .8rem; font-weight:500; box-shadow:none;}
section[data-testid="stSidebar"] .stButton > button[kind="secondary"] {background:transparent; color:#3b4256;}
section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {background:#f1f3fa; color:NAVY;}
section[data-testid="stSidebar"] .stButton > button[kind="primary"] {background:#eef0f8; color:NAVY; font-weight:650;}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {padding-bottom:7.5rem;}

.sf-swoosh-side {align-items:flex-start !important; margin:0 0 1rem 0 !important;}
.sf-swoosh-side svg {margin-left:-.2rem;}
.sf-swoosh {display:flex; flex-direction:column; align-items:center;}
.sf-sidehead {display:flex; align-items:center; gap:.6rem; margin:.2rem 0 1.3rem .1rem;}
.sf-avatar {width:30px; height:30px; border-radius:50%; background:#e6e8f0; color:#3b4256; display:flex; align-items:center; justify-content:center; font-weight:650; font-size:.85rem;}
.sf-name {font-weight:600; color:#1b2437;}
section[data-testid="stSidebar"] .stButton > button > div {justify-content:flex-start !important; gap:.7rem;}
section[data-testid="stSidebar"] .stButton > button {font-size:1rem; padding:.55rem .8rem;}
.st-key-sb_bottom {position:fixed !important; left:0; bottom:0; width:300px !important; padding:.7rem 1rem .8rem 1.9rem; background:#fff; z-index:50; border-top:1px solid #eceef5;}
.st-key-sb_bottom .stButton > button {padding:.5rem .6rem;}
</style>
""".replace("NAVY", NAVY)

ICON_USER = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23222' stroke-width='1.8' stroke-linecap='round'><circle cx='12' cy='8' r='3.6'/><path d='M5 20c0-4 3.2-6 7-6s7 2 7 6'/></svg>"
ICON_MAIL = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23222' stroke-width='1.8' stroke-linejoin='round'><rect x='3' y='5' width='18' height='14' rx='2'/><path d='M3.5 7l8.5 6 8.5-6'/></svg>"
ICON_LOCK = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23222' stroke-width='1.8' stroke-linecap='round'><circle cx='12' cy='12' r='9'/><path d='M12 16V9M9 12l3-3 3 3'/></svg>"
ICON_ID = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%23222' stroke-width='1.8' stroke-linejoin='round'><rect x='3' y='5' width='18' height='14' rx='2'/><circle cx='9' cy='11' r='2'/><path d='M14 10h4M14 14h3M6 16c.6-1.5 1.6-2 3-2s2.4.5 3 2'/></svg>"

AUTH_CSS = """
<style>
[data-testid="stHeader"], [data-testid="stToolbar"], footer {display:none !important;}
section[data-testid="stSidebar"], div[data-testid="stSidebarCollapsedControl"], div[data-testid="collapsedControl"] {display:none;}
.stApp {background:#ececf1;}
.block-container {max-width:100% !important; padding:1rem 1.2rem 0.8rem 1.2rem !important;}
div[data-testid="stHorizontalBlock"] {gap:0 !important; align-items:stretch;}
/* left picture */
.sf-hero {height:calc(100vh - 1.9rem); min-height:620px; border-radius:26px 0 0 26px; position:relative; overflow:hidden;
  background:url("__BG__") center 78% / cover no-repeat;}
.sf-glass {position:absolute; left:14%; bottom:8%; width:66%; padding:1.1rem 1.2rem; border-radius:16px; color:#fff; text-align:center;
  font-size:1.4rem; line-height:1.55; background:rgba(255,255,255,.28); backdrop-filter:blur(10px); -webkit-backdrop-filter:blur(10px);}
/* right panel */
.st-key-rightpanel {background:#fff; border-radius:0 26px 26px 0; min-height:calc(100vh - 1.9rem); padding:3rem 3.2rem; display:flex; flex-direction:column; justify-content:center;}
.st-key-logincard {background:#fff; border-radius:46px; box-shadow:0 22px 60px rgba(30,40,90,.13); padding:2.4rem 2.8rem 2rem 2.8rem; max-width:560px; margin:0 auto; width:100%;}
.sf-swoosh {display:flex; justify-content:center; margin:.4rem 0 2rem 0;}
.sf-field-gap {height:.2rem;}
.st-key-rightpanel input {height:54px; border-radius:10px; font-size:1.08rem; background:#fff;}
.st-key-logincard div[data-baseweb="input"], .st-key-logincard div[data-baseweb="base-input"] {background:#fff; border:1px solid #b9bcc9; border-radius:10px;}
.st-key-rightpanel label {display:none;}
.st-key-forgot_btn {display:flex; justify-content:flex-end; margin:-.3rem 0 .2rem 0;}
.st-key-forgot_btn button {color:NAVY; font-weight:600; font-size:1rem; padding:0; min-height:0; background:none; border:none;}
.st-key-rightpanel div[data-testid="stFormSubmitButton"] > button, .st-key-rightpanel .stButton > button[kind="primary"] {
  background:NAVY; color:#fff; border:none; height:54px; border-radius:10px; font-weight:700; font-size:1.08rem; width:100%;}
.st-key-rightpanel div[data-testid="stFormSubmitButton"], .st-key-rightpanel .stButton {width:100%;}
.st-key-li_login, .st-key-goto_signup, .st-key-su_continue, .st-key-su_create, .st-key-rightpanel div[data-testid="stElementContainer"]:has(> div > button[kind="primary"]) {width:100% !important;}
.st-key-li_login button, .st-key-goto_signup button, .st-key-su_continue button, .st-key-su_create button {width:100% !important;}
.st-key-goto_signup {margin-top:.2rem;}
/* sign up */
.sf-su-title {font-size:2.4rem; font-weight:800; color:#0b0b14; margin:0 0 1.6rem 0;}
.sf-su-sub {font-weight:700; font-size:1rem; color:#0b0b14; margin:0 0 .9rem 0;}
.st-key-signupform {max-width:500px; margin:0 auto; width:100%;}
.st-key-signupform input {border:none !important; background:transparent; height:52px; padding-left:46px !important; font-size:1.08rem;}
.st-key-signupform div[data-baseweb="input"], .st-key-signupform div[data-baseweb="base-input"], .st-key-signupform [data-testid="stTextInputRootElement"], .st-key-signupform [data-testid="stNumberInputContainer"] {background:transparent !important; border:none !important; box-shadow:none !important;}
.st-key-signupform [data-testid="stTextInputRootElement"], .st-key-signupform [data-testid="stNumberInputContainer"] {border-bottom:1px solid #e4e6ee !important; border-radius:0 !important;}
.st-key-signupform input {background-color:transparent !important;}
.st-key-su_name input {background:url("__U__") no-repeat 8px center !important;}
.st-key-su_email input {background:url("__M__") no-repeat 8px center !important;}
.st-key-su_pw input, .st-key-su_pw2 input {background:url("__L__") no-repeat 8px center !important;}
.st-key-su_pid input {background:url("__I__") no-repeat 8px center !important;}
.st-key-su_code input {background:url("__L__") no-repeat 8px center !important;}
.st-key-signin_link {display:flex; justify-content:center;}
.st-key-signin_link button {color:#1db4f5; font-weight:700; font-size:1.02rem; padding:0 .3rem; min-height:0; background:none; border:none;}
.sf-already {text-align:center; font-size:1.02rem; color:#111; padding-top:.1rem;}
.sf-steps {color:#6f7488; font-size:.8rem; margin:-1rem 0 1rem 0;}
div[data-testid="stForm"] {border:none; padding:0;}
.st-key-forgot_btn {width:100% !important; justify-content:flex-end !important;}
.sf-swoosh {flex-direction:column; align-items:center; margin-bottom:1.6rem;}
.st-key-forgot_btn .stButton {display:flex !important; justify-content:flex-end !important; width:100% !important;}
.st-key-forgot_btn .stButton button {justify-content:flex-end !important;}
.st-key-forgot_btn button > div {justify-content:flex-end !important; text-align:right !important;}
div[data-testid="stMainBlockContainer"], .stMainBlockContainer {max-width:100% !important; padding:.8rem 1.2rem .8rem 1.2rem !important;}
.sf-hero {height:calc(100vh - 1.6rem) !important;}
.st-key-rightpanel {min-height:calc(100vh - 1.6rem) !important;}
.st-key-rightpanel button p, .st-key-rightpanel button span {font-size:1.1rem !important;}
.st-key-forgot_btn button p {font-size:1rem !important;}
.st-key-signin_link button p {font-size:1.05rem !important; color:#1db4f5;}
.sf-already {font-size:1.05rem !important;}
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] style), [data-testid="stElementContainer"]:has(style) {display:none !important;}
.block-container, div[data-testid="stMainBlockContainer"], .stMainBlockContainer {padding:0 !important; max-width:100% !important;}
.stApp {background:#fff !important;}
.sf-hero {height:100vh !important; min-height:640px; border-radius:0 !important;}
.st-key-rightpanel {min-height:100vh !important; border-radius:0 !important;}
div[data-testid="stElementContainer"]:has([data-testid="stFormSubmitButton"]), .st-key-rightpanel [data-testid="stFormSubmitButton"] {width:100% !important;}
.st-key-rightpanel [data-testid="stFormSubmitButton"] button {width:100% !important;}
.st-key-forgot_back {width:100% !important; display:flex; justify-content:center;}
.st-key-forgot_back .stButton {display:flex; justify-content:center; width:100%;}
.st-key-forgot_back button, .st-key-forgot_back button p {font-size:1.05rem !important;}
.sf-fine {color:#6f7488; font-size:.9rem; line-height:1.4; margin:.6rem 0 1rem 0;}
.sf-already {padding:0 !important; margin:0; text-align:right !important; font-size:1.05rem !important;}
.st-key-signin_link {justify-content:flex-start !important;}
.st-key-signin_link button {padding:0 !important; min-height:0 !important;}
.st-key-signin_link button p {margin:0 !important; line-height:1.4 !important;}
.sf-already {line-height:23.5px !important; position:relative; top:-7.5px; padding-right:.4rem !important;}
</style>
"""

HIDE_SIDEBAR = ""


def _b64(path):
    import base64
    from pathlib import Path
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
