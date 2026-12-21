"""Dataset Upload & Analysis: upload, check, confirm, run the real model, save, show results."""
import io
from pathlib import Path

import pandas as pd
import streamlit as st

from .. import components as ui
from .. import config, datasets, permissions
from ..ml.analyze import analyze
from ..ml.cache import load_predictor
from ..ml.ingest import UploadError, check_size, prepare, read_table
from ..ml.predictor import ModelNotReady
from .results import show_run

NONE_LABEL = "(none - the actual theft status is unknown)"


def _reset():
    for k in [k for k in st.session_state if k.startswith("up_") and k != "up_file"]:
        del st.session_state[k]


@st.cache_data
def _real_sample():
    if not config.SGCC_CSV.exists():
        return None
    return pd.read_csv(config.SGCC_CSV, nrows=100).to_csv(index=False)


def _format_help(reference):
    with st.expander("What does the file need to look like?"):
        st.markdown(
            "The model was trained on the public **SGCC** electricity table, so the file must follow it:\n\n"
            "- one **row per customer**\n"
            "- a customer ID column (named `CONS_NO` in SGCC)\n"
            f"- **{reference['n_days']:,} daily usage columns**, named like `2014/1/1`, covering "
            f"**{reference['dates'][0]} to {reference['dates'][-1]}**\n"
            "- an optional label column (`FLAG`: 0 = normal, 1 = theft). Leave it out if the real status is unknown.\n\n"
            "Files with other dates are refused, because the clues (such as 'last 30 days') depend on this calendar. "
            "Indian data would need the model to be retrained on local labelled data.")
        header = ["CONS_NO", "FLAG"] + [f"{d.year}/{d.month}/{d.day}" for d in pd.to_datetime(reference["dates"])]
        c1, c2 = st.columns(2)
        c1.download_button("Download the empty format template (CSV)", ",".join(header) + "\n",
                           file_name="gridguard_template.csv", mime="text/csv", key="up_dl_template")
        sample = _real_sample()
        if sample:
            c2.download_button("Download a real sample (100 SGCC customers)", sample,
                               file_name="sgcc_sample_100.csv", mime="text/csv", key="up_dl_sample")


def _workflow(con, emp, predictor):
    df = st.session_state["up_df"]
    name = st.session_state["up_name"]
    st.success(f"Read {len(df):,} rows and {df.shape[1]:,} columns from {name}.")
    ui.section("Preview")
    ui.html_table(df.iloc[:5, :6])
    st.caption("The first 5 rows and 6 columns. The usage columns continue to the right.")

    cols = [str(c) for c in df.columns]
    ui.section("Match the columns")
    a, b = st.columns(2)
    id_col = a.selectbox("Customer ID column", cols, index=cols.index("CONS_NO") if "CONS_NO" in cols else 0, key="up_id")
    options = [NONE_LABEL] + cols
    label_choice = b.selectbox("Theft label column (optional)", options,
                               index=options.index("FLAG") if "FLAG" in cols else 0, key="up_label",
                               help="0 = normal, 1 = theft. Choose 'none' if the real status is unknown.")
    label_col = None if label_choice == NONE_LABEL else label_choice
    ignore = [] if label_col else [c for c in cols if c.upper() in ("FLAG", "LABEL")]
    mapping = (id_col, label_col)

    if st.button("Check the file", key="up_check"):
        with st.spinner("Checking the file ..."):
            report, _ = prepare(df, predictor.reference, id_col, label_col, ignore)
        st.session_state["up_report"] = (mapping, report)

    stored = st.session_state.get("up_report")
    if not stored:
        return
    if stored[0] != mapping:
        return st.info("You changed the column choice. Please check the file again.")
    report = stored[1]
    for problem in report.errors:
        st.error(problem)
    for warning in report.warnings:
        st.warning(warning)
    if not report.ok:
        return st.caption("Fix the problems above and upload the file again.")

    ui.card_row([("Customers", f"{report.info['n_customers']:,}", "ready to analyse", "primary"),
                 ("Days of usage", f"{report.info['n_day_columns']:,}", "match the model's calendar", "good"),
                 ("Missing readings", f"{report.info['missing_share']:.0%}", "filled in like the training data", "primary"),
                 ("Labels", "Yes" if report.info["has_labels"] else "No",
                  "benchmark metrics available" if report.info["has_labels"] else "theft status unknown", "primary")])
    st.write("")
    ui.section("Confirm and run")
    same = datasets.find_same_file(con, st.session_state["up_sha"])
    if same:
        st.warning(f"This exact file was already analysed as '{same['name']}' on {same['uploaded_at']} by "
                   f"{same['full_name']}. Running it again adds a new analysis. Nothing is overwritten.")
    ds_name = st.text_input("Dataset name", value=Path(name).stem, key="up_ds_name")
    agree = st.checkbox("I understand that a suspicious prediction is a pattern that needs inspection, not proof of "
                        "theft, and that this model was trained on SGCC data from China.", key="up_agree")
    if st.button("Run analysis", type="primary", disabled=not (agree and ds_name.strip()), key="up_run"):
        try:
            with st.spinner("Running the model. A large file can take about a minute ..."):
                result = analyze(df, predictor, id_col, label_col, ignore)
                run_id = datasets.save_analysis(con, emp, name=ds_name.strip(), file_name=name,
                                                file_sha256=st.session_state["up_sha"], analysis=result,
                                                predictor=predictor)
        except Exception as problem:
            return st.error(f"The analysis could not be completed, and nothing was saved. ({problem})")
        st.session_state["up_run_id"] = run_id
        st.rerun()


def render(con, emp):
    st.markdown("### Dataset Upload & Analysis")
    if not permissions.can(emp["role"], "upload_dataset"):
        return st.error("Your role is not allowed to upload datasets.")
    try:
        predictor = load_predictor()
    except ModelNotReady as problem:
        return st.error(f"The trained model is not ready. {problem}")

    _format_help(predictor.reference)
    uploaded = st.file_uploader("Choose a CSV, XLSX or XLS file", type=["csv", "xlsx", "xls"], key="up_file")
    if uploaded is None:
        if st.session_state.pop("up_had_file", False):
            _reset()
            st.rerun()
        return ui.empty_state("No file chosen yet",
                              "Drag a file here or use the button above. Nothing is analysed until you confirm.")
    st.session_state["up_had_file"] = True
    sig = (uploaded.name, uploaded.size)
    if st.session_state.get("up_sig") != sig:
        _reset()
        try:
            check_size(uploaded.size)
            data = uploaded.getvalue()
            df = read_table(io.BytesIO(data), uploaded.name)
        except UploadError as problem:
            return st.error(str(problem))
        st.session_state.update(up_sig=sig, up_df=df, up_name=uploaded.name, up_sha=datasets.sha256_of(data))
    _workflow(con, emp, predictor)
    if st.session_state.get("up_run_id"):
        st.divider()
        st.success("Analysis complete and saved. You can find it again on the Analysis History page.")
        show_run(con, emp, st.session_state["up_run_id"], key="up_res")
