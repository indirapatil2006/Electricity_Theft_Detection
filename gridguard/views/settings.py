"""Settings: appearance, own account details and password change."""
import streamlit as st

from .. import config, employees
from ..db import connect

ROLE_LABELS = {"administrator": "Administrator", "data_analyst": "Data Analyst",
               "inspection_officer": "Inspection Officer", "supervisor": "Supervisor"}


def _save_theme():
    emp = st.session_state["employee"]
    choice = "dark" if st.session_state["settings_theme"] == "Dark" else "light"
    con = connect()
    employees.set_theme(con, emp["employee_id"], choice)
    con.close()
    emp["theme"] = choice


def render(con, emp):
    st.markdown("### Settings")
    st.markdown("**Appearance**")
    st.session_state["settings_theme"] = "Dark" if emp["theme"] == "dark" else "Light"   # stay in step with the top-bar switch
    st.radio("Theme", ["Light", "Dark"], horizontal=True,
             key="settings_theme", on_change=_save_theme,
             help="Your choice is saved to your account and used the next time you sign in.")

    st.markdown("**Your account**")
    st.write(f"Name: {emp['full_name']}")
    st.write(f"E-mail: {emp['email']}")
    st.write(f"Role: {ROLE_LABELS[emp['role']]}")
    if emp["is_demo_account"]:
        st.info("This is a demo account for the college demonstration, not a real electricity-board employee.")

    st.markdown("**Change password**")
    with st.form("settings_change_password", clear_on_submit=True):
        old = st.text_input("Current password", type="password", key="set_old")
        new = st.text_input("New password", type="password", key="set_new")
        again = st.text_input("Repeat the new password", type="password", key="set_again")
        submitted = st.form_submit_button("Change password")
    if submitted:
        if new != again:
            st.error("The two new passwords do not match.")
        else:
            try:
                employees.change_password(con, emp["employee_id"], old, new)
                st.success("Password changed.")
            except ValueError as problem:
                st.error(str(problem))

    if emp["role"] == "administrator":
        st.markdown("**Approved company e-mail domains** (read-only)")
        st.write(", ".join("@" + d for d in config.APPROVED_EMAIL_DOMAINS))
