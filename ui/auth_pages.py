"""Design: login, sign-up, sign-out and the checks that keep each role on its own pages."""
from __future__ import annotations

import html

import streamlit as st
from backend import auth, mailer
from backend.data import load_cohort
from config import APP_NAME
from ui.components import cap, card_title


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
    st.markdown("<div class='sf-hero'><div class='sf-glass'><div class='sf-glass-t'>Welcome to StepFlow</div>"
                "<div class='sf-glass-s'>AI-powered biomechanical analysis for flat foot screening.</div></div></div>", unsafe_allow_html=True)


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
        st.markdown(SWOOSH + "<div class='sf-welcome'>Welcome Back</div><div class='sf-welcome-sub'>Sign in to access your account.</div>",
                    unsafe_allow_html=True)
        if st.session_state.pop("just_registered", False):
            st.success("Account created. Sign in below.")
        if st.session_state.pop("just_reset", False):
            st.success("Password changed. Sign in with your new password.")
        st.text_input("Email Address", placeholder="Email Address", key="li_email")
        st.text_input("Password", type="password", placeholder="Password", key="li_pw", on_change=_do_login)  # Enter key logs in
        if st.button("Forgot Password?", key="forgot_btn", type="tertiary"):
            _go("forgot", reset_step=1)
        st.button("Sign In", key="li_login", type="primary", on_click=_do_login)
        if st.session_state.get("li_err"):
            st.error(st.session_state["li_err"])
        if st.button("Create An Account", key="goto_signup", type="secondary"):
            _go("signup", su_step=1)


def _send_code(email: str) -> bool:
    """Sends a reset code unless one went out in the last minute. Returns False only if the email could not be sent."""
    email = email.strip().lower()
    if auth.reset_wait(email) > 0:
        return True
    code = auth.request_reset(email)
    if code:
        return mailer.send_email(email, "Your StepFlow password reset code",
                                 f"Your StepFlow reset code is {code}. It expires in {auth.RESET_MINUTES} minutes.\n"
                                 "If you did not ask for this, you can ignore this email.")
    return True


def _send_code(email: str) -> bool:
    """Sends a reset code unless one went out in the last minute. Returns False only if the email could not be sent."""
    email = email.strip().lower()
    if auth.reset_wait(email) > 0:
        return True
    code = auth.request_reset(email)
    if code:
        return mailer.send_email(email, "Your StepFlow password reset code",
                                 f"Your StepFlow reset code is {code}. It expires in {auth.RESET_MINUTES} minutes.\n"
                                 "If you did not ask for this, you can ignore this email.")
    return True


def _forgot():
    with st.container(key="logincard"):
        st.markdown(SWOOSH + "<div class='sf-welcome'>Reset Your Password</div>", unsafe_allow_html=True)
        if st.session_state.get("reset_step", 1) == 1:
            st.markdown("<div style='text-align:center;color:#6f7488;font-size:.85rem;margin-bottom:1rem'>"
                        "Enter the email address associated with your account to receive a six-digit verification code.</div>", unsafe_allow_html=True)
            with st.form("reset1", border=False):
                email = st.text_input("Email Address", placeholder="Email Address")
                go = st.form_submit_button("Send Verification Code", type="primary")
            if go:
                if _send_code(email):
                    _go("forgot", reset_email=email.strip().lower(), reset_step=2)
                st.error("We could not send the email right now. Please try again later or ask a StepFlow administrator to reset your password.")
        else:
            email = st.session_state["reset_email"]
            st.markdown(f"<div style='text-align:center;color:#6f7488;font-size:.85rem;margin-bottom:1rem'>If an account exists for the email "
                        f"address provided, a verification code will be sent. The code expires in {auth.RESET_MINUTES} minutes.</div>",
                        unsafe_allow_html=True)
            with st.container(key="reset2box"):
                with st.form("reset2", border=False):
                    code = st.text_input("Verification Code", placeholder="Enter six-digit code")
                    pw = st.text_input("New Password", type="password", placeholder="Enter new password")
                    st.markdown("<div class='sf-help'>At least 8 characters, including letters and numbers.</div>", unsafe_allow_html=True)
                    pw2 = st.text_input("Confirm New Password", type="password", placeholder="Re-enter new password")
                    go = st.form_submit_button("Reset Password", type="primary")
            if go:
                ok, msg = auth.confirm_reset(email, code, pw, pw2)
                if ok:
                    _go("login", just_reset=True)
                st.error(msg)
            if st.button("Didn't receive a code? Resend Code", key="resend_btn", type="tertiary"):
                wait = auth.reset_wait(email)
                if wait > 0:
                    st.warning(f"Please wait {wait} seconds before requesting another code.")
                elif _send_code(email):
                    st.success("If an account exists for this email address, a new verification code has been sent.")
                else:
                    st.error("We could not send the email right now. Please try again later.")
        if st.button("Back to Sign In", key="forgot_back", type="tertiary"):
            _go("login")


def _signup():
    with st.container(key="logincard"):
        st.markdown(SWOOSH + "<div class='sf-welcome'>Create an Account</div><div class='sf-welcome-sub'>Enter your details to get started.</div>",
                    unsafe_allow_html=True)
        name = st.text_input("Username", placeholder="Username", key="su_name")
        email = st.text_input("Email Address", placeholder="Email Address", key="su_email")
        pw = st.text_input("Password", type="password", placeholder="Password", key="su_pw")
        pw2 = st.text_input("Confirm Password", type="password", placeholder="Confirm Password", key="su_pw2")
        staff = st.text_input("Staff Code", type="password", placeholder="Staff Code (Optional)", key="su_code")
        st.markdown("<div class='sf-help'>For authorised research staff only. Participants may leave this field blank.</div>", unsafe_allow_html=True)
        st.markdown("<div class='sf-fine'>By continuing you agree that this is a research screening tool, not a medical diagnosis, "
                    "and that your anonymised data may be used for this study.</div>", unsafe_allow_html=True)
        if st.button("Create Account", key="su_continue", type="primary"):
            ok, msg = auth.create_user(name, email, pw, pw2, staff)
            if ok:
                _go("login", just_registered=True)
            st.error(msg)
        c1, c2 = st.columns([1.35, 1], gap="small", vertical_alignment="center")
        c1.markdown("<div class='sf-already'>Already have an account?</div>", unsafe_allow_html=True)
        with c2:
            if st.button("Sign In", key="signin_link", type="tertiary"):
                _go("login")


ICONS = {"My Results": ":material/assignment:", "Overview": ":material/dashboard:", "Cohort Explorer": ":material/filter_alt:",
         "Data Upload": ":material/drive_folder_upload:", "Participant Reports": ":material/description:",
         "Model Evaluation": ":material/monitoring:", "User Management": ":material/group:"}


def _save_theme():
    auth.set_theme(current_user()["id"], "dark" if st.session_state.get("dark") else "light")

SIGNOUT_ICON = ("<svg width='26' height='26' viewBox='0 0 24 24' fill='none' stroke='#152c70' stroke-width='1.8' stroke-linecap='round' "
                "stroke-linejoin='round'><path d='M9 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h4'/><path d='M16 8l4 4-4 4M20 12H9'/></svg>")


@st.dialog("Sign Out", width="small")
def _confirm_sign_out():
    st.markdown(f"<div class='so-icon'>{SIGNOUT_ICON}</div><div class='so-text'>Are you sure you want to sign out of StepFlow?</div>",
                unsafe_allow_html=True)
    a, b = st.columns(2)
    if a.button("Cancel", key="so_cancel", use_container_width=True):
        st.rerun()
    if b.button("Sign Out", key="so_yes", type="primary", use_container_width=True):
        sign_out()

NAV_GROUPS = (("Dashboard", ("Overview",)),
              ("Participant Data", ("Data Upload", "Participant Reports", "Cohort Explorer")),
              ("Research", ("Model Evaluation",)),
              ("Administration", ("User Management",)))

def sidebar(pages: dict, role_label: str) -> None:
    from ui.theme import is_dark
    u = current_user()
    logo = SWOOSH.replace("<svg width='250' height='92'", "<svg width='170' height='62'").replace("sf-swoosh", "sf-swoosh sf-swoosh-side")
    if is_dark():
        logo = logo.replace("#1b2f6e", "#d6ddff")
    with st.sidebar:
        st.markdown(logo + f"<div class='sf-sidehead'><div class='sf-avatar'>{u['username'][:1].upper()}</div>"
                    f"<div><div class='sf-name'>{u['username'][:1].upper() + u['username'][1:]}</div><div class='sf-role'>{role_label}</div></div></div>",
                    unsafe_allow_html=True)
        groups = NAV_GROUPS if u["role"] == "admin" else (("My Assessment", tuple(pages)),)
        for i, (heading, names) in enumerate(groups):
            st.markdown(f"<div class='sf-label sf-group{' sf-group-first' if i == 0 else ''}'>{heading}</div>", unsafe_allow_html=True)
            for name in names:
                if name in pages and st.button(name, key=f"nav_{name}", icon=ICONS.get(name),
                                               type="primary" if st.session_state["page"] == name else "secondary"):
                    st.session_state["page"] = name
                    st.rerun()
        with st.container(key="sb_bottom"):
            st.toggle("Dark mode", key="dark", on_change=_save_theme)
            if st.button("Sign Out", key="signout", icon=":material/logout:"):
                _confirm_sign_out()


def page_users():
    """Admin only: see accounts, link participants to their result, reset a password, switch an account off."""
    if not require_role("admin"):
        return
    st.title("User Management")
    st.caption("Manage user accounts, access permissions and participant record associations.")
    rows = auth.list_users()
    me = current_user()["id"]
    n_admin = sum(r["role"] == "admin" for r in rows)
    for col, label, n in zip(st.columns(3), ("Total Accounts", "Administrators", "Participants"), (len(rows), n_admin, len(rows) - n_admin)):
        with col.container(border=True):
            st.metric(label, n)

    cols = [3, 1.6, 1.6, 2]
    with st.container(border=True, key="user_accounts"):
        card_title("User Accounts")
        st.caption("Manage registered administrator and participant accounts.")
        head = st.columns(cols)
        for h, t in zip(head, ("Name", "Role", "Participant ID", "Actions")):
            h.markdown(f"<div class='u-head'>{t}</div>", unsafe_allow_html=True)
        for r in rows:
            st.divider()
            name = cap(r["username"])
            c = st.columns(cols, vertical_alignment="center")
            off = "" if r["active"] else " <span class='u-off'>Inactive</span>"
            c[0].markdown(f"<div class='u-name'><div class='u-av'>{html.escape(name[:1])}</div><div><b>{html.escape(name)}</b>{off}<br>"
                          f"<span class='u-mail'>{html.escape(r['email'])}</span></div></div>", unsafe_allow_html=True)
            c[1].write("Administrator" if r["role"] == "admin" else "Participant")
            c[2].write("Not Applicable" if r["role"] == "admin" else ("Not Linked" if r["participant_id"] is None else str(r["participant_id"])))
            with c[3]:
                if st.button("Reset Password", key=f"rp{r['id']}"):
                    st.session_state["temp_pw"] = (r["email"], auth.reset_password(r["id"]))
                if r["id"] != me:
                    if r["active"]:
                        if st.button("Deactivate Account", key=f"deact{r['id']}", type="tertiary"):
                            st.session_state["confirm_off"] = r["id"]
                            st.rerun()
                    elif st.button("Activate Account", key=f"act{r['id']}", type="tertiary"):
                        auth.set_active(r["id"], True)
                        st.rerun()
            if st.session_state.get("confirm_off") == r["id"]:
                st.warning(f"Are you sure you want to deactivate the account for **{name}**? The user will no longer be able to access StepFlow.")
                y, n, _ = st.columns([1.4, 1, 4])
                if y.button("Confirm Deactivation", type="primary", key=f"off_yes{r['id']}"):
                    auth.set_active(r["id"], False)
                    st.session_state.pop("confirm_off")
                    st.rerun()
                if n.button("Cancel", key=f"off_no{r['id']}"):
                    st.session_state.pop("confirm_off")
                    st.rerun()
        if "temp_pw" in st.session_state:
            em, pw = st.session_state["temp_pw"]
            st.success(f"Temporary password for {em}: {pw}  (give it to them and ask them to keep it private)")

    parts = [r for r in rows if r["role"] == "participant"]
    with st.container(border=True):
        card_title("Participant Account Linking")
        st.caption("Associate a registered participant account with an existing assessment record to provide access to their individual results.")
        if "flash" in st.session_state:
            st.success(st.session_state.pop("flash"))
        if not parts:
            st.info("No participant accounts yet.")
            return
        coh = load_cohort()
        known = [] if coh is None else sorted(coh["participant_id"].astype(int).tolist())
        if not known:
            st.warning("There are no participant records in the cohort database yet.")
            return
        a, b = st.columns(2)
        who = a.selectbox("Select Participant Account", parts, format_func=lambda r: f"{cap(r['username'])} ({r['email']})", key="link_who")
        taken = {r["participant_id"] for r in parts if r["participant_id"] is not None and r["id"] != who["id"]}
        free = [p for p in known if p not in taken]   # only real records that no other account already uses
        pid = b.selectbox("Select Participant ID", free, index=None, placeholder="Select a record", key=f"link_pid_{who['id']}")
        if who["participant_id"] is not None:
            st.caption(f"{cap(who['username'])} is currently linked to Participant {who['participant_id']}.")
        st.info("Ensure the selected participant ID belongs to the account holder before linking the assessment record.")
        who_name = cap(who["username"])
        if st.button("Link Account", type="primary", key="link_save", icon=":material/link:", disabled=pid is None):
            st.session_state["pending_link"] = (who["id"], int(pid))
            st.rerun()
        if who["participant_id"] is not None and st.button("Remove Link", type="tertiary", key="link_remove"):
            auth.set_participant(who["id"], None)
            st.session_state["flash"] = f"The link for {who_name} was removed."
            st.rerun()
        if pid is not None and st.session_state.get("pending_link") == (who["id"], int(pid)):
            st.warning(f"Please confirm: link **{who_name}** ({who['email']}) to **Participant {int(pid)}**? "
                       "This account holder will be able to see that participant's biomechanical results. "
                       "Verify the account holder's identity before confirming.")
            y, n, _ = st.columns([1.2, 1, 4])
            if y.button("Confirm Link", type="primary", key="link_yes"):
                ok, msg = auth.set_participant(who["id"], int(pid), known)
                st.session_state.pop("pending_link", None)
                if ok:
                    st.session_state["flash"] = f"{who_name} is now linked to Participant {int(pid)}."
                    st.rerun()
                st.error(msg)
            if n.button("Cancel", key="link_no"):
                st.session_state.pop("pending_link", None)
                st.rerun()