"""Design: login, sign-up, sign-out and the checks that keep each role on its own pages."""
from __future__ import annotations

import streamlit as st
from backend import auth, mailer
from backend.data import load_cohort
from ui.components import cap


def current_user() -> dict | None:
    return st.session_state.get("user")


def require_role(role: str) -> bool:
    """Every page calls this first. A participant opening an admin page (or the reverse) is stopped here."""
    u = current_user()
    if u is None or u["role"] != role:
        st.error("You do not have access to this page.")
        return False
    return True


def sign_out():
    st.session_state.clear()
    st.rerun()


SWOOSH = ("<div class='sf-swoosh'><svg width='250' height='92' viewBox='0 0 250 92' role='img' aria-label='StepFlow'>"
          "<defs><mask id='sfm'><rect width='250' height='92' fill='#fff'/><ellipse cx='131' cy='52' rx='112' ry='34' fill='#000'/></mask></defs>"
          "<ellipse cx='122' cy='46' rx='118' ry='40' fill='#1b2f6e' mask='url(#sfm)'/>"
          "<text x='131' y='62' text-anchor='middle' font-family='Source Sans Pro,Arial,sans-serif' font-size='34' font-weight='800' fill='#1b2f6e'>StepFlow</text></svg></div>")


def _hero():
    st.markdown("<div class='sf-hero'><div class='sf-glass'>Welcome to the community<br>sign up to explore</div></div>", unsafe_allow_html=True)


def page_login():
    view = st.session_state.get("auth_view", "login")
    left, right = st.columns([1.1, 1])
    with left:
        _hero()
    with right:
        with st.container(key="rightpanel"):
            {"signup": _signup, "forgot": _forgot}.get(view, _login)()


def _go(view: str, **state):
    st.session_state.pop("li_err", None)
    st.session_state.update(auth_view=view, **state)
    st.rerun()


def _do_login():
    user, msg = auth.authenticate(st.session_state.get("li_email", ""), st.session_state.get("li_pw", ""))
    if user:
        st.session_state.clear()
        st.session_state["user"] = user
        st.session_state["dark"] = auth.get_theme(user["id"]) == "dark"
    else:
        st.session_state["li_err"] = msg


def _login():
    with st.container(key="logincard"):
        st.markdown(SWOOSH, unsafe_allow_html=True)
        if st.session_state.pop("just_registered", False):
            st.success("Account created. Sign in below.")
        if st.session_state.pop("just_reset", False):
            st.success("Password changed. Sign in with your new password.")
        st.text_input("Email Address", placeholder="Email Address", key="li_email")
        st.text_input("Password", type="password", placeholder="Password", key="li_pw", on_change=_do_login)  # Enter key logs in
        if st.button("Forgot Password?", key="forgot_btn", type="tertiary"):
            _go("forgot", reset_step=1)
        st.button("Login", key="li_login", type="primary", on_click=_do_login)
        if st.session_state.get("li_err"):
            st.error(st.session_state["li_err"])
        if st.button("Create An Account", key="goto_signup", type="primary"):
            _go("signup", su_step=1)


def _forgot():
    with st.container(key="logincard"):
        st.markdown(SWOOSH + "<div style='text-align:center;font-weight:800;font-size:1.4rem;margin-bottom:.3rem'>Reset your password</div>",
                    unsafe_allow_html=True)
        if st.session_state.get("reset_step", 1) == 1:
            st.markdown("<div style='text-align:center;color:#6f7488;font-size:.85rem;margin-bottom:1rem'>"
                        "Enter your account email and we will send you a 6-digit code.</div>", unsafe_allow_html=True)
            with st.form("reset1", border=False):
                email = st.text_input("Email Address", placeholder="Email Address")
                go = st.form_submit_button("Send code", type="primary")
            if go:
                code = auth.request_reset(email)
                if code:
                    mailer.send_email(email.strip(), "Your StepFlow password reset code",
                                      f"Your StepFlow reset code is {code}. It expires in {auth.RESET_MINUTES} minutes.\n"
                                      "If you did not ask for this, you can ignore this email.")
                _go("forgot", reset_email=email.strip().lower(), reset_step=2,
                    reset_demo_code=code if (code and not mailer.configured()) else None)
        else:
            email = st.session_state["reset_email"]
            st.markdown(f"<div style='text-align:center;color:#6f7488;font-size:.85rem;margin-bottom:1rem'>If <b>{email}</b> has an account, "
                        f"a code is on its way. It expires in {auth.RESET_MINUTES} minutes.</div>", unsafe_allow_html=True)
            if st.session_state.get("reset_demo_code"):
                st.warning(f"Demo mode (email is not set up on this computer): your code is **{st.session_state['reset_demo_code']}**")
            with st.form("reset2", border=False):
                code = st.text_input("Enter 6-digit code", placeholder="Enter 6-digit code")
                pw = st.text_input("New password", type="password", placeholder="New password (8+ characters, letters and numbers)")
                pw2 = st.text_input("Confirm new password", type="password", placeholder="Confirm new password")
                go = st.form_submit_button("Change password", type="primary")
            if go:
                ok, msg = auth.confirm_reset(email, code, pw, pw2)
                if ok:
                    _go("login", just_reset=True)
                st.error(msg)
        if st.button("Back to sign in", key="forgot_back", type="tertiary"):
            _go("login")


def _signup():
    with st.container(key="signupform"):
        st.markdown("<div class='sf-su-title'>Create your account!</div><div class='sf-su-sub'>Enter your Full Details</div>", unsafe_allow_html=True)
        name = st.text_input("Username", placeholder="Username", key="su_name")
        email = st.text_input("Email", placeholder="Email", key="su_email")
        pw = st.text_input("Password", type="password", placeholder="Password", key="su_pw")
        pw2 = st.text_input("Confirm Password", type="password", placeholder="Confirm Password", key="su_pw2")
        staff = st.text_input("Staff code", type="password", placeholder="Staff code (optional, research staff only)", key="su_code")
        st.markdown("<div class='sf-fine'>By continuing you agree that this is a research screening tool, not a medical diagnosis, "
                    "and that your anonymised data may be used for this study.</div>", unsafe_allow_html=True)
        if st.button("Continue", key="su_continue", type="primary"):
            ok, msg = auth.create_user(name, email, pw, pw2, staff)
            if ok:
                _go("login", just_registered=True)
            st.error(msg)
        c1, c2 = st.columns([1.35, 1], gap="small", vertical_alignment="center")
        c1.markdown("<div class='sf-already'>Already have an account?</div>", unsafe_allow_html=True)
        with c2:
            if st.button("Sign in", key="signin_link", type="tertiary"):
                _go("login")


ICONS = {"My Result": ":material/donut_large:", "Overview": ":material/donut_large:", "Cohort Explorer": ":material/filter_alt:",
         "Data Upload": ":material/folder:", "Reports": ":material/description:", "Model Evaluation": ":material/model_training:",
         "Users": ":material/group:"}


def _save_theme():
    auth.set_theme(current_user()["id"], "dark" if st.session_state.get("dark") else "light")


def sidebar(pages: dict, role_label: str) -> None:
    from ui.theme import is_dark
    u = current_user()
    logo = SWOOSH.replace("<svg width='250' height='92'", "<svg width='170' height='62'").replace("sf-swoosh", "sf-swoosh sf-swoosh-side")
    if is_dark():
        logo = logo.replace("#1b2f6e", "#d6ddff")
    with st.sidebar:
        st.markdown(logo + f"<div class='sf-sidehead'><div class='sf-avatar'>{u['username'][:1].upper()}</div>"
                    f"<div class='sf-name'>{u['username'][:1].upper() + u['username'][1:]}</div></div><div class='sf-label'>Dashboards</div>", unsafe_allow_html=True)
        for name in pages:
            if st.button(name, key=f"nav_{name}", icon=ICONS.get(name), type="primary" if st.session_state["page"] == name else "secondary"):
                st.session_state["page"] = name
                st.rerun()
        with st.container(key="sb_bottom"):
            st.toggle("Dark mode", key="dark", on_change=_save_theme)
            if st.button("Sign Out", key="signout", icon=":material/logout:"):
                sign_out()


def page_users():
    """Admin only: see accounts, link participants to their result, reset a password, switch an account off."""
    if not require_role("admin"):
        return
    st.title("Users")
    rows = auth.list_users()
    me = current_user()["id"]
    st.caption(f"{len(rows)} accounts")
    for r in rows:
        c = st.columns([2.2, 2.6, 1.2, 1.4, 1.4, 1.3])
        c[0].write(r["username"][:1].upper() + r["username"][1:])
        c[1].write(r["email"])
        c[2].write(cap(r["role"]))
        c[3].write("" if r["role"] == "admin" else ("Not linked" if r["participant_id"] is None else f"Participant {r['participant_id']}"))
        if c[4].button("Reset password", key=f"rp{r['id']}"):
            st.session_state["temp_pw"] = (r["email"], auth.reset_password(r["id"]))
        if r["id"] != me:
            label = "Deactivate" if r["active"] else "Activate"
            if c[5].button(label, key=f"ac{r['id']}"):
                auth.set_active(r["id"], not r["active"])
                st.rerun()
    if "temp_pw" in st.session_state:
        em, pw = st.session_state["temp_pw"]
        st.success(f"Temporary password for {em}: {pw}  (give it to them and ask them to keep it private)")
    parts = [r for r in rows if r["role"] == "participant"]
    st.subheader("Link a participant account to a screening result")
    st.caption("A new participant account shows no result until you link it to their participant ID (the number on their screening slip).")
    if not parts:
        st.info("No participant accounts yet.")
        return
    coh = load_cohort()
    known = None if coh is None else coh["participant_id"].astype(int).tolist()
    a, b, c = st.columns([2.5, 1.2, 1])
    who = a.selectbox("Account", parts, format_func=lambda r: f"{r['username']} ({r['email']})", key="link_who")
    pid = b.number_input("Participant ID", min_value=0, step=1, value=int(who["participant_id"] or 0), key=f"link_pid_{who['id']}")
    c.markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)
    if c.button("Save link", type="primary", key="link_save"):
        ok, msg = auth.set_participant(who["id"], int(pid) if pid else None, known)
        (st.success if ok else st.error)(msg)
        if ok:
            st.rerun()
