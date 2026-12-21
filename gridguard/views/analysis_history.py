"""Every analysis ever run, searchable, with its results one click away."""
import pandas as pd
import streamlit as st

from .. import components as ui
from .. import datasets, permissions
from ..ui_extra import run_action, show_flash
from .results import show_run


def render(con, emp):
    if emp["role"] not in ("administrator", "data_analyst", "supervisor"):
        return st.error("Your role cannot open analysis history.")
    st.markdown("### Analysis History")
    show_flash()
    a, b, c = st.columns([2, 1, 1])
    search = a.text_input("Search by dataset or file name", key="hist_search")
    since = b.date_input("From date", value=None, key="hist_since")
    until = c.date_input("To date", value=None, key="hist_until")
    runs = datasets.list_runs(con, search, since, until)
    if runs.empty:
        return ui.empty_state("No analyses found", "Upload a dataset on the Dataset Upload page, or change the filters.")

    table = runs[["run_id", "run_at", "dataset", "method", "run_by", "n_customers", "n_suspicious", "n_normal"]].rename(
        columns={"run_id": "Analysis", "run_at": "Date", "dataset": "Dataset", "method": "Method", "run_by": "Run by",
                 "n_customers": "Customers", "n_suspicious": "Suspicious", "n_normal": "Normal"})
    ui.html_table(table)
    st.write("")
    labels = {int(r.run_id): f"#{r.run_id} · {r.dataset} · {r.run_at}" for r in runs.itertuples()}
    chosen = st.selectbox("Open an analysis", list(labels), format_func=lambda k: labels[k], key="hist_pick")
    if permissions.can(emp["role"], "remove_dataset"):
        info = datasets.run_info(con, chosen)
        with st.expander("Remove this dataset"):
            kept = datasets.inspection_count(con, info["dataset_id"])
            st.write(f"'{info['dataset']}' will disappear from Screening, the Dashboard, Analysis History and the "
                     "customer lists. Screening and the Dashboard go back to the SGCC benchmark if it was selected there.")
            st.write(f"**{kept:,} inspection record(s)** are linked to this dataset. Inspection history is permanent: "
                     "those records, the customer timelines and the audit log are never deleted. "
                     "Customers who were inspected stay in Customer Management.")
            sure = st.checkbox("I understand this hides the dataset for everyone.", key=f"rm_ok_{chosen}")
            if st.button("Remove dataset", disabled=not sure, type="primary", key=f"rm_btn_{chosen}"):
                run_action(datasets.archive_dataset, con, emp, info["dataset_id"],
                           done=f"'{info['dataset']}' was removed. Inspection history was kept.")
    st.divider()
    show_run(con, emp, chosen, key=f"hist{chosen}")
