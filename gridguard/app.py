"""GridGuard AI - Employee Portal.   Run from the project root:   streamlit run gridguard/app.py"""
import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from gridguard import audit, auth, employees, permissions, stats, theme
from gridguard.db import connect, init_db
from gridguard.views import analysis_history, dashboard, dataset_upload, screening, settings

st.set_page_config(page_title="GridGuard AI", page_icon="⚡", layout="wide")

ROLE_LABELS = {"administrator": "Administrator", "data_analyst": "Data Analyst",
               "inspection_officer": "Inspection Officer", "supervisor": "Supervisor"}

# Pages that exist so far. Later phases add Dataset Upload, Customers, Inspections, Reports and more.
# A page only appears if the role is allowed to open it AND it has been built.
IMPLEMENTED = {
    "Dashboard": (dashboard.render, "dashboard", ":material/dashboard:", True),
    "Screening": (screening.render, "screening", ":material/speed:", False),
    "Dataset Upload": (dataset_upload.render, "dataset-upload", ":material/upload_file:", False),
    "Analysis History": (analysis_history.render, "analysis-history", ":material/history:", False),
    "Settings": (settings.render, "settings", ":material/settings:", False),
}

_GRID = ('<svg viewBox="0 0 400 90" width="100%" height="90" fill="none" stroke="#7FB0FF" stroke-width="1.8" '
         'stroke-linecap="round" stroke-linejoin="round">'
         '<path d="M10 70 L70 30 L130 60 L190 20 L250 55 L310 25 L390 65"/>'
         '<circle cx="70" cy="30" r="5"/><circle cx="130" cy="60" r="5"/><circle cx="190" cy="20" r="5"/>'
         '<circle cx="250" cy="55" r="5"/><circle cx="310" cy="25" r="5"/>'
         '<path d="M190 20 L190 6 M183 13 H197" opacity=".7"/></svg>')


# ----------------------------------------------------------------- small actions (run before the page redraws)
def _toggle_theme():
    """The switch in the top bar: on = dark mode."""
    emp = st.session_state["employee"]
    new = "dark" if st.session_state["theme_toggle"] else "light"
    con = connect()
    employees.set_theme(con, emp["employee_id"], new)
    con.close()
    emp["theme"] = new


def _mark_read():
    emp = st.session_state["employee"]
    con = connect()
    con.execute("UPDATE notifications SET read_at = datetime('now') WHERE employee_id = ? AND read_at IS NULL",
                (emp["employee_id"],))
    con.commit()
    con.close()


def _logout():
    emp = st.session_state["employee"]
    con = connect()
    audit.log(con, emp["employee_id"], "logout", "employee", emp["employee_id"])
    con.close()
    st.session_state.clear()


# ----------------------------------------------------------------- screens
def login_screen(con):
    _, middle, _ = st.columns([1, 1.5, 1])
    with middle:
        st.markdown(f'<div class="gg-hero">{_GRID}<div class="gg-hero-name">GridGuard AI</div>'
                    '<div class="gg-hero-tag">Smarter Detection. Better Inspections.</div></div>', unsafe_allow_html=True)
        st.write("")
        st.markdown("#### GridGuard AI – Employee Portal")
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
                   "(An e-mail reset needs a mail server, which this prototype does not have.)")


def change_password_screen(con, emp):
    _, middle, _ = st.columns([1, 1.5, 1])
    with middle:
        st.markdown("#### Choose a new password")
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


def topbar(con, emp, page_title):
    brand, bell, mode, profile = st.columns([5, 1, 2, 2], vertical_alignment="center")
    brand.markdown(f'<div class="gg-brand">Grid<b>Guard</b> AI</div>'
                   f'<div class="gg-page">{html.escape(page_title)}</div>', unsafe_allow_html=True)
    rows, unread = stats.notifications(con, emp["employee_id"])
    with bell.popover(str(unread), icon=":material/notifications:"):
        if not rows:
            st.caption("No notifications yet.")
        for r in rows:
            mark = "" if r["read_at"] else "● "
            st.markdown(f"{mark}{r['message']}")
            st.caption(r["created_at"])
        if unread:
            st.button("Mark all as read", key="mark_read", on_click=_mark_read)
    dark = emp["theme"] == "dark"
    st.session_state["theme_toggle"] = dark          # keep the switch in step with the saved theme
    mode.toggle(":material/dark_mode: Dark mode" if dark else ":material/light_mode: Light mode",
                key="theme_toggle", on_change=_toggle_theme,
                help="Switch between light and dark mode. Your choice is saved to your account.")
    with profile.popover(emp["full_name"], icon=":material/account_circle:"):
        st.write(f"**{ROLE_LABELS[emp['role']]}**")
        st.caption(emp["email"] + ("  ·  demo account" if emp["is_demo_account"] else ""))
        st.button("Logout", key="logout_top", on_click=_logout)


def _page(fn, con, emp):
    def runner():
        fn(con, emp)
    return runner


def main():
    con = init_db()
    try:
        emp = st.session_state.get("employee")
        if not emp:
            theme.apply("light")
            return login_screen(con)
        theme.apply(emp["theme"])
        if emp["must_change_password"]:
            return change_password_screen(con, emp)
        pages = [st.Page(_page(IMPLEMENTED[name][0], con, emp), title=name, icon=IMPLEMENTED[name][2],
                         url_path=IMPLEMENTED[name][1], default=IMPLEMENTED[name][3])
                 for name in permissions.allowed_pages(emp["role"]) if name in IMPLEMENTED]
        page = st.navigation(pages, position="sidebar")
        with st.sidebar:
            st.divider()
            st.write(f"**{emp['full_name']}**")
            st.caption(ROLE_LABELS[emp["role"]])
            st.button("Logout", key="logout", on_click=_logout)
        topbar(con, emp, page.title)
        page.run()
    finally:
        con.close()


main()
