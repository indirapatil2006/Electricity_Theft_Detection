"""Customer Management: find a customer, see why they were flagged, and start or request an inspection."""
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from .. import components as ui
from .. import datasets, inspections as svc, permissions
from ..ui_extra import badge, inspected_banner, outcome_badge, run_action, show_flash, status_badge, timeline_html

STATUS_CHOICES = ["All"] + list(svc.STATUS_LABELS)
MAX_TABLE_ROWS = 5000


def _assign_form(con, emp, pk, ext, active):
    officers = svc.officers(con)
    if not officers:
        return st.info("There is no active inspection officer yet. An administrator must create one.")
    names = {o["employee_id"]: f"{o['full_name']} ({o['open_jobs']} open)" for o in officers}
    waiting = active is not None            # a re-inspection waiting for an officer
    with st.form(f"assign_{pk}"):
        who = st.selectbox("Inspection officer", list(names), format_func=names.get, key=f"as_who_{pk}")
        day = st.date_input("Inspection date", value=date.today() + timedelta(days=1), min_value=date.today(),
                            key=f"as_day_{pk}")
        go = st.form_submit_button("Assign re-inspection" if waiting else "Assign inspection")
    if go:
        run_action(svc.assign, con, emp, pk, who, day, done=f"Inspection for customer {ext} assigned.")


def _reinspect_form(con, emp, pk, ext):
    if permissions.can(emp["role"], "approve_reinspection"):
        officers = svc.officers(con)
        names = {o["employee_id"]: f"{o['full_name']} ({o['open_jobs']} open)" for o in officers}
        with st.form(f"reinsp_{pk}"):
            reason = st.text_area("Reason for inspecting again (required)", key=f"ri_reason_{pk}",
                                  help="Saved on the new inspection and on the customer timeline.")
            who = st.selectbox("Inspection officer", list(names), format_func=names.get, key=f"ri_who_{pk}") if names else None
            day = st.date_input("Inspection date", value=date.today() + timedelta(days=1), min_value=date.today(),
                                key=f"ri_day_{pk}")
            go = st.form_submit_button("Start re-inspection")
        if go:
            if who is None:
                st.error("There is no active inspection officer yet.")
            else:
                run_action(svc.start_reinspection, con, emp, pk, reason, who, day,
                           done=f"Re-inspection for customer {ext} assigned.")
    elif permissions.can(emp["role"], "request_reinspection"):
        with st.form(f"reqre_{pk}"):
            reason = st.text_area("Why does this customer need another inspection? (required)", key=f"rq_reason_{pk}")
            go = st.form_submit_button("Request re-inspection")
        if go:
            run_action(svc.request_reinspection, con, emp, pk, reason,
                       done="Re-inspection requested. A supervisor will decide.")


def _profile(con, emp, pk, theme):
    prof = svc.customer_profile(con, emp, pk)
    cust, pred, status = prof["customer"], prof["prediction"], prof["status"]
    flagged = bool(pred and pred["is_suspicious"])
    last = prof["last_completed"]
    st.markdown(f"#### Customer {cust['external_id']}")
    head = status_badge(status)
    if pred:
        head += badge("Flagged by the model" if flagged else "Not flagged", "warn" if flagged else "good")
    if last and status != "not_inspected":
        head += outcome_badge(last["outcome"])
    st.markdown(head, unsafe_allow_html=True)
    st.caption(f"Source: {cust['source_system']}  ·  First added: {cust['created_at']}")
    inspected_banner(con, emp, customer_pk=pk)

    if pred:
        ui.card_row([("Suspicion score", "" if pred["score"] is None else f"{pred['score']:.3f}",
                      "0 = normal, 1 = very unusual", "warn"),
                     ("Rank in analysis", f"#{pred['rank_in_run']}" if pred["rank_in_run"] else "–", pred["dataset"], "primary"),
                     ("Inspection status", svc.STATUS_LABELS[status], "worked out from the records", "primary")])
        st.markdown('<div class="gg-note" style="margin-top:10px">A model score is a reason to look, not proof. '
                    "Only an inspection officer's recorded outcome can confirm theft.</div>", unsafe_allow_html=True)
    else:
        st.info("This customer has not been scored by any analysis yet.")

    tabs = st.tabs(["Inspection", "Why flagged", "Usage", "Timeline"])
    with tabs[0]:
        active, req = prof["active"], prof["open_request"]
        if active:
            who = f" with {active['officer']}" if active["officer"] else ""
            st.markdown(f'<div class="gg-warnbox">Active inspection #{active["inspection_id"]}: '
                        f'{svc.STATUS_LABELS[active["status"]].lower()}{who}. '
                        "A customer can have only one active inspection at a time.</div>", unsafe_allow_html=True)
            if active["reinspection_reason"]:
                st.caption(f"Re-inspection reason: {active['reinspection_reason']}")
            if (active["status"] == "pending" and active["assigned_to"] is None
                    and permissions.can(emp["role"], "assign_inspection")):
                st.write("")
                _assign_form(con, emp, pk, cust["external_id"], active)
            elif permissions.can(emp["role"], "assign_inspection"):
                st.caption("To change it, open Inspection Management.")
        elif last or req:
            if req:
                st.markdown(f'<div class="gg-warnbox">Re-inspection requested by {req["requester"]} on '
                            f'{req["requested_at"]}: {req["reason"]}</div>', unsafe_allow_html=True)
            if last:
                st.caption(f"Last inspection #{last['inspection_id']} finished {last['completed_at']}: "
                           f"{svc.OUTCOMES[last['outcome']]}.")
            st.write("")
            _reinspect_form(con, emp, pk, cust["external_id"])
        elif permissions.can(emp["role"], "assign_inspection"):
            _assign_form(con, emp, pk, cust["external_id"], None)
        else:
            st.caption("Only a supervisor or administrator can assign an inspection.")
    with tabs[1]:
        expl = datasets.explanation_for(con, pred["run_id"], pk) if pred else None
        if expl:
            ui.html_table(pd.DataFrame({"Clue": [e["name"] for e in expl],
                                        "This customer's value": [f"{e['value']:.2f}" for e in expl],
                                        "Effect": [e["effect"] for e in expl],
                                        "Strength": [f"{e['strength']:.2f}" for e in expl]}))
            st.caption("These clues moved the score the most. They do not prove theft.")
        else:
            ui.empty_state("No explanation saved", "Explanations are stored for customers the model flagged.")
    with tabs[2]:
        series = datasets.series_for(con, pred["run_id"], pk) if pred else None
        if series is None:
            ui.empty_state("No usage stored", "No weekly usage is stored for this customer.")
        else:
            ui.line(series, "Week", "Average daily usage (kWh)", theme)
    with tabs[3]:
        st.markdown(timeline_html(svc.timeline(con, emp, pk)), unsafe_allow_html=True)


def render(con, emp):
    if emp["role"] not in ("administrator", "data_analyst", "supervisor", "inspection_officer"):
        return st.error("Your role cannot open customer management.")
    st.markdown("### Customer Management")
    show_flash()
    officer = emp["role"] == "inspection_officer"
    if officer:
        st.caption("You see only the customers assigned to you.")

    a, b, c = st.columns([2, 2, 1.4], vertical_alignment="bottom")
    search = a.text_input("Search by customer ID (start of the ID)", key="cm_search")
    status = b.selectbox("Inspection status", STATUS_CHOICES, key="cm_status",
                         format_func=lambda s: "All" if s == "All" else svc.STATUS_LABELS[s])
    flagged_only = c.checkbox("Flagged only", key="cm_flagged")
    df = svc.list_customers(con, emp, search, status, flagged_only, limit=1_000_000)
    if df.empty:
        return ui.empty_state("No customers found",
                              "Nothing is assigned to you yet." if officer else
                              "Upload a dataset on the Dataset Upload page, or change the filters.")

    ui.card_row([("Customers shown", f"{len(df):,}", "match the filters", "primary"),
                 ("Flagged by model", f"{int(df['flagged'].fillna(0).sum()):,}", "a reason to look, not proof", "warn"),
                 ("With an active inspection", f"{int(df['status'].isin(svc.ACTIVE).sum()):,}", "pending, assigned or in progress", "primary"),
                 ("Theft confirmed", f"{int((df['outcome'] == 'theft_confirmed').sum()):,}", "by an inspection officer", "bad")])
    st.write("")
    table = pd.DataFrame({
        "Customer ID": df["Customer ID"].str.slice(0, 12), "Source": df["Source"],
        "Suspicion score": df["score"].map(lambda s: "–" if pd.isna(s) else f"{s:.3f}"),
        "Model": df["flagged"].map(lambda f: "–" if pd.isna(f) else ("Flagged" if f else "Not flagged")),
        "Inspection status": df["status"].map(svc.STATUS_LABELS),
        "Latest outcome": df["outcome"].map(lambda o: svc.OUTCOMES.get(o, "") if isinstance(o, str) else ""),
        "Officer": df["officer"].fillna("")})
    ui.html_table(table.head(MAX_TABLE_ROWS))
    st.caption(f"All {len(df):,} customers are in the table." if len(df) <= MAX_TABLE_ROWS else
               f"The table shows the first {MAX_TABLE_ROWS:,} of {len(df):,}. Use the search box to reach the rest.")

    st.write("")
    ui.section("Open a customer")
    pool = df.head(300)
    labels = {int(pk): f"{ext[:12]} · {svc.STATUS_LABELS[stat]}" + ("" if pd.isna(score) else f" · score {score:.3f}")
              for pk, ext, stat, score in zip(pool["customer_pk"], pool["Customer ID"], pool["status"], pool["score"])}
    if len(df) > len(pool):
        st.caption("The list holds the 300 highest-scored matches. Type more of the ID above to narrow it.")
    pick = st.selectbox("Customer", list(labels), format_func=labels.get, key="cm_pick")
    st.divider()
    _profile(con, emp, pick, emp["theme"])
