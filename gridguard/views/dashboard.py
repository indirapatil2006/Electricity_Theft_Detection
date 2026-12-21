"""The main dashboard. Every card and chart comes from real database records."""
import pandas as pd
import streamlit as st

from .. import components as ui
from .. import inspections as svc
from .. import stats
from ..ui_extra import dataset_picker


def render(con, emp):
    theme = emp["theme"]
    officer = emp["role"] == "inspection_officer"
    st.markdown("### Dashboard")
    source = {"kind": "benchmark"}
    if not officer:
        source = dataset_picker(con, "dash_source", "SGCC benchmark (model test customers)", default="latest")
    if source["kind"] == "dataset":
        s = stats.overview(con, emp, run_id=source["run_id"])
        scope = "in the selected dataset"
    else:
        bench = None if officer else stats.benchmark_counts()
        s = stats.overview(con, emp, benchmark=bench)
        scope = "SGCC benchmark, not uploaded data"

    st.markdown('<div class="gg-note">A suspicious prediction is a usage pattern worth inspecting, not proof of theft. '
                "Only an inspection officer's recorded outcome counts as confirmed.</div>", unsafe_allow_html=True)
    st.write("")

    if s["officer"]:
        st.caption("Showing the inspections assigned to you.")
        ui.card_row([("Pending inspections", s["pending"] + s["assigned"], "assigned to you", "primary"),
                     ("In progress", s["in_progress"], "started by you", "primary"),
                     ("Completed", s["completed"], "finished by you", "good")])
        st.write("")
        ui.card_row([("Confirmed theft cases", s["theft_confirmed"], "recorded by you", "bad"),
                     ("Cleared after inspection", s["no_theft_found"], "no theft found", "good")])
    else:
        ui.card_row([("Customers analysed", f"{s['customers']:,}", scope, "primary"),
                     ("Suspicious predictions", f"{s['suspicious']:,}", "model output, not confirmed", "warn"),
                     ("Normal predictions", f"{s['normal']:,}", "model output", "good"),
                     ("Pending inspections", s["pending"] + s["assigned"], "waiting or assigned", "primary")])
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
                     "Prediction", "Customers", {"Suspicious": "signal", "Normal": "primary"}, theme)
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
            ui.line(runs.rename(columns={"n_suspicious": "Suspicious customers"}), "Analysis date", "Suspicious customers", theme, "signal")
        else:
            ui.empty_state("No analyses yet", "Each completed analysis adds one point to this trend.")

    if not s["officer"]:
        ui.section("Weekly consumption trend")
        if source["kind"] == "dataset":
            trend, n = stats.weekly_trend(con, dataset_id=source["dataset_id"])
        else:
            trend, n = stats.benchmark_trend()
        if not trend.empty:
            ui.line(trend, "Week", "Average daily usage (kWh)", theme)
            st.caption(f"Average of the first {n:,} customers in the selected dataset.")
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
            mine = svc.list_inspections(con, emp, status="active")
            if mine.empty:
                ui.empty_state("Nothing assigned to you", "Inspections a supervisor assigns to you are listed here.")
            else:
                mine = mine.sort_values("scheduled_date", na_position="last")
                ui.html_table(pd.DataFrame({
                    "Customer ID": mine["customer"].str.slice(0, 12),
                    "Status": mine["status"].map(svc.STATUS_LABELS),
                    "Scheduled": mine["scheduled_date"].fillna(""),
                    "Re-inspection": mine["reinspection_of"].map(lambda x: "" if pd.isna(x) else "Yes")}).head(10))
                st.caption("Open Customer Management or Inspection Management to start one.")
        elif source["kind"] == "dataset":
            ui.section("Recently flagged customers")
            ui.html_table(stats.recently_flagged(con, run_id=source["run_id"]), "No flagged customers",
                          "The highest-scoring customers of this dataset appear here.")
        else:
            ui.section("Recently flagged customers")
            ui.empty_state("See the Screening page", "The benchmark ranking is shown on the Screening page.")
    if not s["officer"]:
        ui.section("Dataset analysis history")
        runs = stats.analysis_runs(con)
        if not runs.empty:
            runs = runs.rename(columns={"run_at": "Date", "dataset": "Dataset", "method": "Method",
                                        "n_suspicious": "Suspicious", "n_normal": "Normal"})[
                ["Date", "Dataset", "Method", "Suspicious", "Normal"]]
        ui.html_table(runs, "No analyses yet", "Completed analyses are listed here with their dataset and method.")
