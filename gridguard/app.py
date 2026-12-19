"""GridGuard AI - Employee Portal.   Run from the project root:   streamlit run gridguard/app.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from gridguard import audit, auth, employees, permissions
from gridguard.db import init_db

st.set_page_config(page_title="GridGuard AI - Employee Portal", page_icon="⚡", layout="centered")

ROLE_LABELS = {"administrator": "Administrator", "data_analyst": "Data Analyst",
               "inspection_officer": "Inspection Officer", "supervisor": "Supervisor"}


def login_screen(con):
    st.title("GridGuard AI – Employee Portal")
    st.caption("Smarter Detection. Better Inspections.")
    st.write("Welcome. Sign in with your official company e-mail. Access is for authorised "
             "electricity distribution employees only.")
    with st.form("login"):
        email = st.text_input("Official company e-mail", key="login_email")
        password = st.text_input("Password", type="password", key="login_password")
        submitted = st.form_submit_button("Sign in securely")
    if submitted:
        employee, message = auth.authenticate(con, email, password)
        if employee:
            st.session_state["employee"] = employee
            st.rerun()
        st.error(message)
    st.caption("Forgot your password? Ask your administrator to reset it. "
               "(E-mail based reset needs a mail server, which this prototype does not have.)")


def change_password_screen(con, emp):
    st.title("Choose a new password")
    st.info("For security, you must change your password before continuing.")
    with st.form("change_password"):
        old = st.text_input("Current password", type="password", key="cp_old")
        new = st.text_input("New password", type="password", key="cp_new")
        again = st.text_input("Repeat the new password", type="password", key="cp_again")
        submitted = st.form_submit_button("Change password")
    if submitted:
        if new != again:
            st.error("The two new passwords do not match.")
            return
        try:
            employees.change_password(con, emp["employee_id"], old, new)
        except ValueError as problem:
            st.error(str(problem))
            return
        st.session_state["employee"]["must_change_password"] = 0
        st.rerun()


def home_screen(con, emp):
    with st.sidebar:
        st.markdown("### GridGuard AI")
        st.write(f"**{emp['full_name']}**")
        st.caption(f"{ROLE_LABELS[emp['role']]}" + ("  ·  demo account" if emp["is_demo_account"] else ""))
        if st.button("Logout"):
            audit.log(con, emp["employee_id"], "logout", "employee", emp["employee_id"])
            st.session_state.clear()
            st.rerun()
    st.title("Welcome, " + emp["full_name"])
    st.success(f"You are signed in as {ROLE_LABELS[emp['role']]}.")
    st.markdown("**Pages your role can open** (they are built in the next phases):")
    for page in permissions.allowed_pages(emp["role"]):
        st.write(f"- {page}")


def main():
    con = init_db()
    try:
        emp = st.session_state.get("employee")
        if not emp:
            login_screen(con)
        elif emp["must_change_password"]:
            change_password_screen(con, emp)
        else:
            home_screen(con, emp)
    finally:
        con.close()


main()
