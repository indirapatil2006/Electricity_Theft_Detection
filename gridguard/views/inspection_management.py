"""Inspection Management: officers do their inspections here; supervisors assign, move and decide."""
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from .. import components as ui
from .. import inspections as svc, permissions
from ..ui_extra import outcome_badge, run_action, show_flash, status_badge

STATUS_FILTER = ["active", "All", "pending", "assigned", "in_progress", "completed", "cancelled"]
FILTER_LABELS = {"active": "Active (open)", "All": "All"} | svc.STATUS_LABELS


def _table(df):
    return pd.DataFrame({
        "#": df["inspection_id"], "Customer": df["customer"].str.slice(0, 12),
        "Status": df["status"].map(svc.STATUS_LABELS), "Officer": df["officer"].fillna("Not assigned"),
        "Date": df["scheduled_date"].fillna(""), "Outcome": df["outcome"].map(lambda o: svc.OUTCOMES.get(o, "") if isinstance(o, str) else ""),
        "Type": df["reinspection_of"].map(lambda r: "" if pd.isna(r) else "Re-inspection")})


def _officer_actions(con, emp, row):
    iid = int(row["inspection_id"])
    st.markdown(status_badge(row["status"]) + outcome_badge(row["outcome"]), unsafe_allow_html=True)
    st.caption(f"Customer {row['customer']}  ·  scheduled {row['scheduled_date'] or 'no date'}")
    if row["reinspection_reason"]:
        st.caption(f"Re-inspection reason: {row['reinspection_reason']}")
    if row["status"] == "assigned":
        if st.button("Start inspection", key=f"start_{iid}", type="primary"):
            run_action(svc.start, con, emp, iid, done="Inspection started.")
    if row["status"] in ("assigned", "in_progress"):
        with st.form(f"outcome_{iid}"):
            outcome = st.radio("What did you find?", list(svc.OUTCOMES), format_func=svc.OUTCOMES.get,
                               index=None, key=f"oc_{iid}")
            remarks = st.text_area("Remarks (required: what you saw and did)", key=f"rm_{iid}")
            st.caption("This is final. A completed inspection cannot be edited. If more work is needed, "
                       "a re-inspection is created as a new record.")
            go = st.form_submit_button("Submit outcome")
        if go:
            if outcome is None:
                st.error("Choose what you found.")
            else:
                run_action(svc.submit_outcome, con, emp, iid, outcome, remarks, done="Outcome recorded.")
    elif row["status"] == "completed":
        st.write(f"**Remarks:** {row['remarks']}")


def _manager_actions(con, emp, row):
    iid, status = int(row["inspection_id"]), row["status"]
    st.markdown(status_badge(status) + outcome_badge(row["outcome"]), unsafe_allow_html=True)
    st.caption(f"Customer {row['customer']}  ·  officer {row['officer'] or 'not assigned'}  ·  "
               f"scheduled {row['scheduled_date'] or 'no date'}")
    if row["reinspection_reason"]:
        st.caption(f"Re-inspection reason: {row['reinspection_reason']}")
    if status == "completed":
        return st.write(f"**Remarks:** {row['remarks']}")
    if status == "cancelled":
        return st.write(f"**Reason for cancelling:** {row['remarks']}")
    if not permissions.can(emp["role"], "assign_inspection"):
        return
    officers = svc.officers(con)
    names = {o["employee_id"]: f"{o['full_name']} ({o['open_jobs']} open)" for o in officers}
    if status in ("pending", "assigned") and names:
        with st.form(f"move_{iid}"):
            who = st.selectbox("Officer", list(names), format_func=names.get, key=f"mv_who_{iid}")
            day = st.date_input("Date", value=date.today() + timedelta(days=1), min_value=date.today(), key=f"mv_day_{iid}")
            go = st.form_submit_button("Assign" if status == "pending" else "Move to this officer")
        if go:
            fn = svc.assign if status == "pending" else svc.reassign
            target = (row["customer_pk"] if status == "pending" else iid)
            run_action(fn, con, emp, int(target), who, day, done="Inspection updated.")
    with st.form(f"cancel_{iid}"):
        reason = st.text_area("Reason for cancelling (required)", key=f"cx_{iid}")
        go = st.form_submit_button("Cancel this inspection")
    if go:
        run_action(svc.cancel, con, emp, iid, reason, done="Inspection cancelled.")


def _requests(con, emp):
    reqs = svc.list_requests(con)
    if reqs.empty:
        return ui.empty_state("No re-inspection requests", "Requests from officers appear here for a decision.")
    ui.html_table(pd.DataFrame({"Request": reqs["request_id"], "Customer": reqs["customer"].str.slice(0, 12),
                                "Requested by": reqs["requester"], "When": reqs["requested_at"], "Reason": reqs["reason"]}))
    if not permissions.can(emp["role"], "approve_reinspection"):
        return st.caption("A supervisor or administrator decides these requests.")
    st.write("")
    labels = {int(r.request_id): f"#{r.request_id} · {r.customer[:12]}" for r in reqs.itertuples()}
    pick = st.selectbox("Request", list(labels), format_func=labels.get, key="im_req")
    a, b = st.columns(2)
    if a.button("Approve", key="im_approve", type="primary"):
        run_action(svc.decide_reinspection, con, emp, pick, True,
                   done="Approved. A new inspection is waiting for an officer.")
    if b.button("Reject", key="im_reject"):
        run_action(svc.decide_reinspection, con, emp, pick, False, done="Request rejected.")


def render(con, emp):
    if not permissions.can(emp["role"], "submit_inspection_outcome") and not permissions.can(emp["role"], "assign_inspection"):
        return st.error("Your role cannot open inspection management.")
    officer = emp["role"] == "inspection_officer"
    st.markdown("### Inspection Management")
    show_flash()
    st.caption("Your inspections. Record what you find on site." if officer else
               "All inspections. Assign, move or cancel active ones, and decide re-inspection requests.")

    a, b = st.columns([1, 2], vertical_alignment="bottom")
    flt = a.selectbox("Show", STATUS_FILTER, format_func=FILTER_LABELS.get, key="im_filter")
    find = b.text_input("Customer ID (start of the ID)", key="im_find")
    df = svc.list_inspections(con, emp, flt, find)
    allrows = svc.list_inspections(con, emp)
    n = lambda s: int((allrows["status"] == s).sum()) if not allrows.empty else 0
    ui.card_row([("Waiting for an officer", f"{n('pending'):,}", "not assigned yet", "primary"),
                 ("Assigned", f"{n('assigned'):,}", "not started", "primary"),
                 ("In progress", f"{n('in_progress'):,}", "officer is on site", "primary"),
                 ("Completed", f"{n('completed'):,}", "final records", "good")])
    st.write("")
    tab_names = ["Inspections", "Re-inspection requests"]
    tabs = st.tabs(tab_names)
    with tabs[0]:
        if df.empty:
            ui.empty_state("No inspections here", "Nothing is assigned to you yet." if officer else
                           "Assign a customer from Customer Management, or change the filter.")
        else:
            ui.html_table(_table(df), max_height=360)
            st.caption(f"All {len(df):,} inspections are in the table.")
            st.write("")
            labels = {int(r.inspection_id): f"#{r.inspection_id} · {r.customer[:12]} · {svc.STATUS_LABELS[r.status]}"
                      for r in df.head(300).itertuples()}
            pick = st.selectbox("Open an inspection", list(labels), format_func=labels.get, key="im_pick")
            row = df[df["inspection_id"] == pick].iloc[0]
            st.divider()
            (_officer_actions if officer else _manager_actions)(con, emp, row)
    with tabs[1]:
        _requests(con, emp)
