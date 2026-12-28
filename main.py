import streamlit as st

st.set_page_config(page_title="StepFlow", page_icon="🦶", layout="wide") 

from ui.admin_pages import page_admin, page_check, page_cohort, page_report, page_upload  # noqa: E402
from ui.auth_pages import current_user, page_login, page_users, sidebar  # noqa: E402
from ui.style import apply_style  # noqa: E402
from ui.user_pages import page_user  # noqa: E402

from ui.theme import patch_plotly  # noqa: E402

patch_plotly()
from backend import auth, db  # noqa: E402

db.ensure_ready()
user = current_user()
if user is not None:   # an account switched off (or re-linked) by an admin takes effect on the next click
    fresh = auth.get_user(user["id"])
    if fresh is None or not fresh["active"]:
        st.session_state.clear()
        st.rerun()
    user["participant_id"] = fresh["participant_id"]
apply_style(logged_in=user is not None)

if user is None:
    page_login()
    st.stop()

ROLE_PAGES = {
    "participant": {"My Results": page_user},
    "admin": {"Overview": page_admin, "Cohort Explorer": page_cohort, "Data Upload": page_upload,
              "Participant Reports": page_report, "Model Evaluation": page_check, "User Management": page_users},
}
PAGES = ROLE_PAGES[user["role"]]
if st.session_state.get("page") not in PAGES:
    st.session_state["page"] = list(PAGES)[0]

sidebar(PAGES, {"admin": "Administrator"}.get(user["role"], "Participant"))
PAGES[st.session_state["page"]]()
