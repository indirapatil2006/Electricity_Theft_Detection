"""Screening: the benchmark screening dashboard from the original project, now inside GridGuard AI.

It reads the files that  python src/sgcc_export.py  already created (scores, weekly usage, trained model) and
shows: the inspection budget slider with live results, the comparison with random picking, the
"why was this customer flagged" page, the four-model comparison and the About and limits notes.

Privacy rule: the SGCC theft labels (true_flag) are BENCHMARK labels, not field inspection results. Only roles
allowed to 'view_benchmark_labels' (administrator, data analyst) see them. Everyone else sees scores only.
"""
from pathlib import Path

import altair as alt
import joblib
import numpy as np
import pandas as pd
import streamlit as st
import xgboost as xgb

from .. import components as ui
from .. import datasets, permissions
from ..ui_extra import dataset_picker, inspected_banner
from ..ml.names import NAMES
from ..theme import colours

ROOT = Path(__file__).resolve().parent.parent.parent
SCORES_PATH = ROOT / "models" / "sgcc_scores.parquet"
WEEKLY_PATH = ROOT / "models" / "sgcc_weekly.npy"
MODEL_PATH = ROOT / "models" / "xgboost_sgcc.joblib"
RESULTS_PATH = ROOT / "models" / "results_sgcc_v2.csv"

PICKER_ROWS = 300         # how many top customers the dropdown lists (the search box finds any customer)


@st.cache_data(show_spinner=False)
def _table():
    return pd.read_parquet(SCORES_PATH)


@st.cache_data(show_spinner=False)
def _weekly():
    return np.load(WEEKLY_PATH)


@st.cache_resource(show_spinner=False)
def _bundle():
    return joblib.load(MODEL_PATH)


def _short(cid):
    cid = str(cid)
    return cid if len(cid) <= 14 else cid[:12] + "…"


def _gains_chart(view, total_thieves, theme):
    c = colours(theme)
    n = len(view)
    pct = np.arange(1, 101)
    cum = view["true_flag"].to_numpy().cumsum() / max(total_thieves, 1)
    ours = [float(cum[max(int(n * p / 100) - 1, 0)] * 100) for p in pct]
    data = pd.DataFrame({"% of customers inspected": np.tile(pct, 2),
                         "% of thieves found": ours + [float(p) for p in pct],
                         "Line": ["Our model"] * 100 + ["Random picking"] * 100})
    chart = (alt.Chart(data).mark_line(strokeWidth=2.5)
             .encode(x=alt.X("% of customers inspected:Q", title="% of customers inspected"),
                     y=alt.Y("% of thieves found:Q", title="% of thieves found"),
                     color=alt.Color("Line:N", title=None,
                                     scale=alt.Scale(domain=["Our model", "Random picking"], range=[c["primary"], c["muted"]])),
                     strokeDash=alt.StrokeDash("Line:N", legend=None,
                                               scale=alt.Scale(domain=["Our model", "Random picking"], range=[[1, 0], [5, 4]])),
                     tooltip=["Line", "% of customers inspected", "% of thieves found"])
             .properties(height=280, width="container"))
    st.altair_chart(ui._style(chart, theme), theme=None)


def _usage_chart(weeks, usage, theme):
    c = colours(theme)
    normal = float(np.median(usage))
    data = pd.DataFrame({"Week": np.tile(weeks, 2),
                         "Average daily usage (kWh)": np.concatenate([usage, np.full(len(usage), normal)]),
                         "Line": ["Weekly average usage"] * len(usage) + ["This customer's normal (median week)"] * len(usage)})
    chart = (alt.Chart(data).mark_line(strokeWidth=2.2)
             .encode(x=alt.X("Week:T", title=None), y=alt.Y("Average daily usage (kWh):Q", title="Average daily usage (kWh)"),
                     color=alt.Color("Line:N", title=None,
                                     scale=alt.Scale(domain=["Weekly average usage", "This customer's normal (median week)"],
                                                     range=[c["primary"], c["signal"]])),
                     tooltip=["Line", "Week", "Average daily usage (kWh)"])
             .properties(height=280, width="container"))
    st.altair_chart(ui._style(chart, theme), theme=None)


def render(con, emp):
    if not permissions.can(emp["role"], "view_screening"):
        return st.error("Your role cannot open the screening page.")

    theme = emp["theme"]
    st.markdown("### Screening")
    source = dataset_picker(con, "scr_source", "SGCC benchmark (model test customers)")
    benchmark = source["kind"] == "benchmark"
    if benchmark:
        if not (SCORES_PATH.exists() and WEEKLY_PATH.exists() and MODEL_PATH.exists()):
            return ui.empty_state("Screening data not found",
                                  "From the project root, run:  python src/sgcc_export.py  and then reload this page.")
        table, weekly, bundle = _table(), _weekly(), _bundle()
        model, features = bundle["model"], bundle["features"]
        cutoff = float(bundle["cutoff"])
        has_labels = True
    else:
        from ..ml.reference import load_reference
        cutoff = float(source["cutoff"])
        has_labels = bool(source["has_labels"])
    show_labels = permissions.can(emp["role"], "view_benchmark_labels") and has_labels
    if not benchmark:
        table = datasets.screening_table(con, source["run_id"], source["dataset_id"], load_reference(), show_labels)

    st.markdown('<div class="gg-note"><b>Prototype trained on a public benchmark (SGCC, China).</b> This is not Indian '
                "commercial data. A high score means a <i>suspicious usage pattern</i>, not proof of theft. Every flagged "
                "customer needs a field inspection before anything is concluded.</div>", unsafe_allow_html=True)
    st.write("")

    # ---------------------------------------------------------------- controls
    left, right = st.columns([3, 2], vertical_alignment="bottom")
    budget = left.slider("Inspection budget: visit the riskiest ...% of customers", 1, 30, 10, key="scr_budget",
                         help="A utility can only inspect a limited number of customers. This sets how many.")
    include_train = False
    if permissions.can(emp["role"], "view_benchmark_labels"):
        include_train = right.checkbox("Also include customers the model learned from", value=False, key="scr_train",
                                       help="Off is the honest view: only customers the model has never seen. "
                                            "Customers it trained on look unrealistically easy.")

    view = table if include_train else table[table["split"] == "test"]
    view = view.sort_values("score", ascending=False).reset_index(names="row")
    view["rank"] = np.arange(1, len(view) + 1)
    n_total = len(view)
    k = max(1, int(n_total * budget / 100))
    flagged = view.head(k)

    if n_total == 0:
        return ui.empty_state("No unseen customers", "Every customer in this dataset was used to train the model. "
                              "Tick 'Also include customers the model learned from' to see them.")
    st.caption(f"Ranking {n_total:,} customers ({'all customers' if include_train else 'customers the model never saw'}).")

    # ---------------------------------------------------------------- summary cards
    if show_labels and int(view["true_flag"].sum()) == 0:
        ui.card_row([("Customers to inspect", f"{k:,}", f"{budget}% of {n_total:,}", "primary"),
                     ("Real thieves", "0", "none among these customers in the benchmark labels", "good")])
    elif show_labels:
        total_thieves = int(view["true_flag"].sum())
        caught = int(flagged["true_flag"].sum())
        base = total_thieves / n_total
        ui.card_row([
            ("Customers to inspect", f"{k:,}", f"{budget}% of {n_total:,}", "primary"),
            ("Real thieves found", f"{caught:,} of {total_thieves:,}", "SGCC benchmark labels", "good"),
            ("Share of flags that were real", f"{caught / k:.0%}", f"{(caught / k) / base:.1f}x better than random", "good"),
            ("Share of all thieves found", f"{caught / total_thieves:.0%}", f"random picking finds about {budget}%", "primary"),
        ])
    else:
        above = int((view["score"] >= cutoff).sum())
        ui.card_row([
            ("Customers to inspect", f"{k:,}", f"{budget}% of {n_total:,}", "primary"),
            ("Score cutoff", f"{cutoff:.2f}", "chosen on validation customers", "primary"),
            ("Above the cutoff", f"{above:,}", f"{above / n_total:.0%} of ranked customers", "warn"),
        ])
    st.write("")

    t1, t2, t3, t4 = st.tabs(["Riskiest customers", "Customer detail", "Model comparison", "About and limits"])

    # ---------------------------------------------------------------- tab 1: the ranked list
    with t1:
        ui.section(f"The {k:,} riskiest customers")
        cols = ["rank", "customer_id", "score"] + (["true_flag"] if show_labels else [])
        full = flagged[cols].rename(columns={"rank": "Rank", "customer_id": "Customer ID", "score": "Suspicion score",
                                             "true_flag": "SGCC label (benchmark only)"})
        full["Suspicion score"] = full["Suspicion score"].round(3)
        if show_labels:
            full["SGCC label (benchmark only)"] = full["SGCC label (benchmark only)"].map({1: "Thief", 0: "Honest"})
        shown = full.copy()
        shown["Customer ID"] = shown["Customer ID"].map(_short)
        ui.html_table(shown, max_height=520)
        st.caption(f"All {k:,} customers are in the table. Scroll inside it; the header row stays in place. "
                   "The download below has the full customer IDs.")
        st.download_button("Download this inspection list (CSV)", full.to_csv(index=False),
                           file_name="inspection_list.csv", mime="text/csv", key="scr_dl")

        if show_labels and int(view["true_flag"].sum()) > 0:
            st.write("")
            ui.section("How much better than random picking?")
            st.caption("Inspect customers in order of score. The curve shows the share of all thieves you would find. "
                       "The dashed line is random picking.")
            _gains_chart(view, total_thieves, theme)

    # ---------------------------------------------------------------- tab 2: why was this customer flagged
    with t2:
        ui.section("Why was this customer flagged?")
        query = st.text_input("Find a customer by ID (any part of it)", key="scr_search",
                              placeholder="For example B0FBF0").strip().upper()
        pool = view[view["customer_id"].str.upper().str.contains(query, regex=False)] if query else view
        if pool.empty:
            return ui.empty_state("No customer matches", "Check the ID, or clear the search box.")
        pool = pool.head(PICKER_ROWS)
        labels = {int(r.row): f"#{int(r.rank)} · {_short(r.customer_id)} · score {float(r.score):.2f}" for r in pool.itertuples()}
        pick = st.selectbox("Choose a customer", list(labels), format_func=lambda key: labels[key], key="scr_pick")
        if len(view) > PICKER_ROWS and not query:
            st.caption(f"The list shows the {PICKER_ROWS} riskiest customers. Type part of an ID above to find any other customer.")
        rec = view[view["row"] == pick].iloc[0]

        cards = [("Suspicion score", f"{rec['score']:.2f}", f"cutoff {cutoff:.2f}", "warn" if rec["score"] >= cutoff else "good"),
                 ("Rank", f"#{int(rec['rank'])}", f"of {n_total:,} customers", "primary")]
        if show_labels:
            cards.append(("SGCC label (benchmark only)", "Thief" if rec["true_flag"] == 1 else "Honest",
                          "not a field inspection result", "primary"))
        ui.card_row(cards)
        inspected_banner(con, emp, external_id=rec["customer_id"])
        st.write("")

        if benchmark:
            usage = weekly[int(pick)]
            weeks = pd.date_range(bundle["start_date"], periods=len(usage), freq="7D")
            _usage_chart(weeks, usage, theme)
            st.caption("Sustained stretches well below the normal line are what many theft patterns look like. "
                       "Closed shops, holidays and broken meters can look the same.")

            row = rec[features].astype(float).to_frame().T
            contribs = model.get_booster().predict(xgb.DMatrix(row), pred_contribs=True)[0][:-1]
            reasons = pd.DataFrame({
                "Clue": [NAMES.get(f, f) for f in features],
                "This customer's value": [f"{rec[f]:.2f}" for f in features],
                "Effect on score": np.where(contribs > 0, "raises suspicion", "lowers suspicion"),
                "Strength": np.abs(contribs).round(2),
            }).sort_values("Strength", ascending=False).head(6)
            ui.section("What pushed the score the most")
            ui.html_table(reasons)
            st.caption("These show what moved the model's score. They do not prove theft, "
                       "and they do not say why the customer behaves this way.")
        else:
            series = datasets.series_for(con, source["run_id"], int(pick))
            if series is None:
                ui.empty_state("No usage stored", "No weekly usage is stored for this customer.")
            else:
                _usage_chart(series["Week"].to_numpy(), series["Average daily usage (kWh)"].to_numpy(), theme)
            expl = datasets.explanation_for(con, source["run_id"], int(pick))
            ui.section("What pushed the score the most")
            if expl:
                ui.html_table(pd.DataFrame({"Clue": [e["name"] for e in expl],
                                            "This customer's value": [f"{e['value']:.2f}" for e in expl],
                                            "Effect on score": [e["effect"] for e in expl],
                                            "Strength": [f"{e['strength']:.2f}" for e in expl]}))
                st.caption("These show what moved the model's score. They do not prove theft.")
            else:
                st.info("Explanations are saved for suspicious customers only.")

    # ---------------------------------------------------------------- tab 3: model comparison
    with t3:
        ui.section("Four models compared on the SGCC benchmark")
        if RESULTS_PATH.exists():
            ui.html_table(pd.read_csv(RESULTS_PATH))
        else:
            ui.empty_state("Comparison table not found", "Run  python src/sgcc_train_v2.py  to create it.")
        base_rate = float(table["true_flag"].mean()) if benchmark else 0.085   # 8.5% of SGCC customers are thieves
        st.markdown(
            "- **PR-AUC** is the main score: how well real thieves are ranked near the top. "
            f"Guessing scores about {base_rate:.3f}.\n"
            "- **ROC-AUC**: the chance a random thief is ranked above a random honest customer (0.5 = guessing).\n"
            "- **Precision**: of those flagged, the share that were real thieves.\n"
            "- **Recall**: of all real thieves, the share that were flagged.\n"
            "- **F1** changes a lot with the chosen cutoff, so compare models mostly by PR-AUC.")

    # ---------------------------------------------------------------- tab 4: about and limits
    with t4:
        ui.section("About and limits")
        st.markdown(
            "**What this is.** A screening tool. It ranks customers by how unusual their electricity usage looks, "
            "so inspectors can start with the riskiest ones.\n\n"
            "**Data.** The public SGCC benchmark from China, with real theft labels. Its customer types are not stated, "
            "and it is not Indian commercial data.\n\n"
            "**What it cannot do.**\n"
            "- It cannot prove theft. Closed shops, holidays and faulty meters also look unusual.\n"
            "- Most flags are false alarms, so inspections are still needed.\n"
            "- Results on this benchmark do not carry over automatically to Indian shops.\n"
            "- There are no confirmed Indian theft labels, which is the main research gap.\n\n"
            "**Customer IDs** are anonymised codes from the dataset. "
            "The SGCC labels are benchmark labels, never inspection results. Only an inspection officer can record a real outcome.")
