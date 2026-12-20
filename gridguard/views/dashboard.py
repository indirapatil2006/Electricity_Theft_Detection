"""The main dashboard. Every card and chart comes from real database records."""
import pandas as pd
import streamlit as st

from .. import components as ui
from .. import stats


def render(con, emp):
    theme = emp["theme"]
    s = stats.overview(con, emp)

    st.markdown(f"### Good to see you, {emp['full_name'].split()[0]}")
    st.markdown('<div class="gg-note"><b>Remember:</b> a suspicious prediction is a pattern that deserves a look, '
                "not proof of theft. Only an inspection officer's recorded result counts as confirmed.</div>",
                unsafe_allow_html=True)
    st.write("")

    if s["officer"]:
        st.caption("Showing the inspections assigned to you.")
        ui.card_row([("Pending inspections", s["pending"] + s["assigned"], "assigned to you", "warn"),
                     ("In progress", s["in_progress"], "started by you", "primary"),
                     ("Completed", s["completed"], "finished by you", "good")])
        st.write("")
        ui.card_row([("Confirmed theft cases", s["theft_confirmed"], "recorded by you", "bad"),
                     ("Cleared after inspection", s["no_theft_found"], "no theft found", "good")])
    else:
        ui.card_row([("Customers analysed", f"{s['customers']:,}", "latest result per customer", "primary"),
                     ("Suspicious predictions", f"{s['suspicious']:,}", "model output, not confirmed", "warn"),
                     ("Normal predictions", f"{s['normal']:,}", "model output", "good"),
                     ("Pending inspections", s["pending"] + s["assigned"], "waiting or assigned", "warn")])
        st.write("")
        ui.card_row([("Inspections in progress", s["in_progress"], "being carried out", "primary"),
                     ("Completed inspections", s["completed"], "finished", "good"),
                     ("Confirmed theft cases", s["theft_confirmed"], "recorded by officers", "bad"),
                     ("Cleared after inspection", s["no_theft_found"], "no theft found", "good")])

    st.write("")
    left, right = st.columns(2)
    with left:
        ui.section("Suspicious versus normal predictions")
        if s["officer"]:
            ui.empty_state("Not part of your view", "Model predictions are shown to analysts and supervisors.")
        elif s["customers"]:
            ui.donut(pd.DataFrame({"Prediction": ["Suspicious", "Normal"], "Customers": [s["suspicious"], s["normal"]]}),
                     "Prediction", "Customers", {"Suspicious": "warn", "Normal": "primary"}, theme)
        else:
            ui.empty_state("No analysis yet", "When a data analyst uploads a dataset and runs an analysis, the split appears here.")
    with right:
        ui.section("Inspection progress")
        counts = {"Pending": s["pending"], "Assigned": s["assigned"], "In progress": s["in_progress"], "Completed": s["completed"]}
        if sum(counts.values()):
            ui.bars(pd.DataFrame({"Status": list(counts), "Inspections": list(counts.values())}), "Status", "Inspections", theme)
        else:
            ui.empty_state("No inspections yet", "Inspections appear here once a supervisor assigns a flagged customer.")

    left, right = st.columns(2)
    with left:
        ui.section("Inspection outcomes (recorded by officers)")
        outcomes = {"Theft confirmed": s["theft_confirmed"], "No theft found": s["no_theft_found"],
                    "Inconclusive": s["inconclusive"], "Further investigation": s["further_investigation"]}
        if sum(outcomes.values()):
            ui.bars(pd.DataFrame({"Outcome": list(outcomes), "Cases": list(outcomes.values())}), "Outcome", "Cases", theme, "good")
        else:
            ui.empty_state("No completed inspections", "Outcomes are shown only after an officer submits a result.")
    with right:
        ui.section("Suspicious customers per analysis")
        runs = stats.analysis_runs(con) if not s["officer"] else pd.DataFrame()
        if not runs.empty:
            runs = runs.sort_values("run_at")
            runs["Analysis date"] = pd.to_datetime(runs["run_at"])
            ui.line(runs.rename(columns={"n_suspicious": "Suspicious customers"}), "Analysis date", "Suspicious customers", theme, "warn")
        else:
            ui.empty_state("No analyses yet", "Each completed analysis adds one point to this trend.")

    if not s["officer"]:
        ui.section("Weekly consumption trend")
        trend, n = stats.weekly_trend(con)
        if not trend.empty:
            ui.line(trend, "Week", "Average daily usage (kWh)", theme)
            st.caption(f"Average of the first {n:,} customers in the latest dataset that has stored usage.")
        else:
            ui.empty_state("No consumption data stored", "Weekly usage appears here once a dataset with usage history has been analysed.")

    left, right = st.columns(2)
    with left:
        ui.section("Recent activity")
        ui.html_table(pd.DataFrame(stats.recent_activity(con, emp)), "No activity yet",
                      "Uploads, analyses and inspection steps will be listed here.")
    with right:
        if s["officer"]:
            ui.section("Your assigned customers")
            ui.empty_state("Assignments arrive in Phase 7", "Customers assigned to you will be listed here.")
        else:
            ui.section("Recently flagged customers")
            ui.html_table(stats.recently_flagged(con), "No flagged customers",
                          "The highest-scoring customers of the latest analysis appear here.")
    if not s["officer"]:
        ui.section("Dataset analysis history")
        runs = stats.analysis_runs(con)
        if not runs.empty:
            runs = runs.rename(columns={"run_at": "Date", "dataset": "Dataset", "method": "Method",
                                        "n_suspicious": "Suspicious", "n_normal": "Normal"})[
                ["Date", "Dataset", "Method", "Suspicious", "Normal"]]
        ui.html_table(runs, "No analyses yet", "Completed analyses are listed here with their dataset and method.")
