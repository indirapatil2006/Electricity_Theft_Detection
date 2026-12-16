"""
Electricity theft SCREENING dashboard (prototype on the public SGCC benchmark).

Run from the project root:
    streamlit run dashboard/app_sgcc.py

Before the first run:   python src/sgcc_export.py
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import streamlit as st
import xgboost as xgb

ROOT = Path(__file__).resolve().parent.parent
SCORES_PATH = ROOT / "models" / "sgcc_scores.parquet"
WEEKLY_PATH = ROOT / "models" / "sgcc_weekly.npy"
MODEL_PATH = ROOT / "models" / "xgboost_sgcc.joblib"
RESULTS_PATH = ROOT / "models" / "results_sgcc_v2.csv"

st.set_page_config(page_title="Electricity theft screening (prototype)", layout="wide")

# Plain-English names for the clues (1.0 = "same as the customer's usual level")
NAMES = {
    "mean": "Average daily usage",
    "cv": "How jumpy daily usage is",
    "max_over_mean": "Biggest day vs average (1.0 = average)",
    "p10_over_median": "Low days vs typical day (1.0 = typical)",
    "p90_over_median": "High days vs typical day (1.0 = typical)",
    "zero_share": "Share of days with zero usage",
    "low_day_share": "Share of days below half of normal",
    "skew": "Lopsidedness of daily usage",
    "trend_last_vs_first_180": "Last 6 months vs first 6 months (1.0 = same)",
    "last_90_vs_overall": "Last 90 days vs overall average (1.0 = same)",
    "last_30_vs_overall": "Last 30 days vs overall average (1.0 = same)",
    "week_min_over_median": "Lowest week vs typical week (1.0 = typical)",
    "low_week_share": "Share of weeks below half of normal",
    "week_cv": "How jumpy weekly usage is",
    "biggest_weekly_drop": "Biggest week-to-week drop (1.0 = no drop)",
    "biggest_weekly_jump": "Biggest week-to-week jump (1.0 = no jump)",
    "weekend_over_weekday": "Weekend vs weekday usage (1.0 = equal)",
    "autocorr_lag1": "How much a day resembles the day before",
    "autocorr_lag7": "How much a day resembles the same day last week",
    "month_min_over_mean": "Lowest month vs average month (1.0 = average)",
    "month_max_over_mean": "Highest month vs average month (1.0 = average)",
    "month_cv": "How jumpy monthly usage is",
    "biggest_month_drop": "Biggest month-to-month drop (1.0 = no drop)",
    "biggest_month_jump": "Biggest month-to-month jump (1.0 = no jump)",
    "low_month_share": "Share of months far below normal",
    "min_4w_vs_prev12w": "Worst 4-week stretch vs the 12 weeks before (1.0 = same)",
    "share_4w_below_60pct": "Share of 4-week stretches below 60% of before",
    "max_4w_vs_prev12w": "Best 4-week stretch vs the 12 weeks before",
    "peer_corr": "Match with the typical customer's yearly pattern",
    "peer_abs_dev": "Distance from the typical customer's pattern",
    "peer_last13_ratio": "Last 13 weeks vs typical customers (1.0 = same)",
    "peer_last4_ratio": "Last 4 weeks vs typical customers (1.0 = same)",
    "longest_zero_run": "Longest streak of zero-usage days",
    "n_zero_runs": "Number of zero-usage streaks",
    "trailing_zero_run": "Zero-usage streak at the very end of the data",
    "p25_over_median": "Lower quarter vs typical day (1.0 = typical)",
    "p75_over_median": "Upper quarter vs typical day (1.0 = typical)",
    "kurtosis": "How extreme the spikes are",
    "mean_abs_diff_over_mean": "Day-to-day change vs average usage",
}
for k in range(7):
    NAMES[f"dow{k}_ratio"] = f"{['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][k]} usage vs average (1.0 = average)"

# ------------------------------------------------------------------ load files
if not (SCORES_PATH.exists() and WEEKLY_PATH.exists() and MODEL_PATH.exists()):
    st.error("Dashboard data not found. From the project root, run:  python src/sgcc_export.py")
    st.stop()


@st.cache_data
def load_table():
    return pd.read_parquet(SCORES_PATH)


@st.cache_data
def load_weekly():
    return np.load(WEEKLY_PATH)


@st.cache_resource
def load_model():
    return joblib.load(MODEL_PATH)


table, weekly, bundle = load_table(), load_weekly(), load_model()
model, FEATURES = bundle["model"], bundle["features"]

# ------------------------------------------------------------------ header
st.title("Electricity theft screening dashboard")
st.warning(
    "**Prototype on a public benchmark (SGCC, China).** This is not Indian commercial data. "
    "A high score means a *suspicious usage pattern*, not proof of theft. "
    "Any real use would need field inspection of every flagged customer."
)

# ------------------------------------------------------------------ sidebar
st.sidebar.header("Settings")
include_train = st.sidebar.checkbox(
    "Also include customers the model learned from", value=False,
    help="Off is the honest view: only customers the model has never seen. "
         "Customers it trained on look unrealistically easy.")
budget = st.sidebar.slider(
    "Inspection budget: visit the riskiest ...% of customers", 1, 30, 10,
    help="Utilities can only inspect a limited number of customers. This sets how many.")

view = table if include_train else table[table["split"] == "test"]
view = view.sort_values("score", ascending=False).reset_index(names="row")
view["rank"] = np.arange(1, len(view) + 1)

n_total = len(view)
k = max(1, int(n_total * budget / 100))
flagged = view.head(k)
thieves_total = int(view["true_flag"].sum())
caught = int(flagged["true_flag"].sum())
base_rate = thieves_total / n_total

st.sidebar.caption(
    f"Showing {n_total:,} customers "
    f"({'all' if include_train else 'unseen test customers only'}). "
    "The 'SGCC label' is shown only to demonstrate how well the ranking works. "
    "In real use you would not know it.")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Customers to inspect", f"{k:,}", f"{budget}% of {n_total:,}", delta_color="off")
c2.metric("Real thieves found", f"{caught:,} of {thieves_total:,}")
c3.metric("Share of flags that were real", f"{caught / k:.0%}",
          f"{(caught / k) / base_rate:.1f}x better than random", delta_color="normal")
c4.metric("Share of all thieves found", f"{caught / thieves_total:.0%}",
          f"random picking finds about {budget}%", delta_color="off")

tab1, tab2, tab3, tab4 = st.tabs(
    ["Riskiest customers", "Customer detail", "Model comparison", "About and limits"])

# ------------------------------------------------------------------ tab 1
with tab1:
    st.subheader(f"The {k:,} riskiest customers")
    shown = flagged[["rank", "customer_id", "score", "true_flag"]].rename(columns={
        "rank": "Rank", "customer_id": "Customer ID",
        "score": "Suspicion score", "true_flag": "SGCC label (demo only)"})
    shown["Suspicion score"] = shown["Suspicion score"].round(3)
    shown["SGCC label (demo only)"] = shown["SGCC label (demo only)"].map({1: "Thief", 0: "Honest"})
    st.dataframe(shown.head(500), hide_index=True)
    if k > 500:
        st.caption(f"Showing the top 500 of {k:,}. The download has all {k:,}.")
    st.download_button("Download this inspection list (CSV)", shown.to_csv(index=False),
                       file_name="inspection_list.csv", mime="text/csv")

    st.subheader("How much better than random picking?")
    st.caption("Inspect customers in order of score. The curve shows what share of all thieves "
               "you would have found. The dotted-style straight line is random picking.")
    pct = np.arange(1, 101)
    cum = view["true_flag"].to_numpy().cumsum() / max(thieves_total, 1)
    gains = pd.DataFrame({
        "Using our model": [cum[max(int(n_total * p / 100) - 1, 0)] * 100 for p in pct],
        "Random picking": pct.astype(float)}, index=pct)
    gains.index.name = "% of customers inspected"
    st.line_chart(gains, y_label="% of thieves found")

# ------------------------------------------------------------------ tab 2
with tab2:
    st.subheader("Why was this customer flagged?")
    options = flagged.head(200)
    labels = {int(r.row): f"#{int(r.rank)} · {str(r.customer_id)[:10]}… · score {float(r.score):.2f}"
              for r in options.itertuples()}
    pick = st.selectbox("Choose a flagged customer", list(labels),
                        format_func=lambda key: labels[key])
    rec = view[view["row"] == pick].iloc[0]

    a, b, c = st.columns(3)
    a.metric("Suspicion score", f"{rec['score']:.2f}")
    b.metric("Rank", f"#{int(rec['rank'])} of {n_total:,}")
    c.metric("SGCC label (demo only)", "Thief" if rec["true_flag"] == 1 else "Honest")

    usage = weekly[int(pick)]
    weeks = pd.date_range(bundle["start_date"], periods=len(usage), freq="7D")
    chart = pd.DataFrame({"Weekly average usage": usage,
                          "This customer's normal (median week)": float(np.median(usage))},
                         index=weeks)
    st.line_chart(chart, y_label="Average daily usage (kWh)")
    st.caption("Sustained stretches well below the normal line are what many theft patterns look like. "
               "Closed shops, holidays and broken meters can look the same.")

    row = rec[FEATURES].astype(float).to_frame().T
    contribs = model.get_booster().predict(xgb.DMatrix(row), pred_contribs=True)[0][:-1]
    reasons = pd.DataFrame({
        "Clue": [NAMES.get(f, f) for f in FEATURES],
        "This customer's value": [f"{rec[f]:.2f}" for f in FEATURES],
        "Effect on score": np.where(contribs > 0, "raises suspicion", "lowers suspicion"),
        "Strength": np.abs(contribs).round(2),
    }).sort_values("Strength", ascending=False).head(6)
    st.markdown("**What pushed the score the most**")
    st.dataframe(reasons, hide_index=True)
    st.caption("These show what moved the model's score. They do not prove theft, "
               "and they do not say why the customer behaves this way.")

# ------------------------------------------------------------------ tab 3
with tab3:
    st.subheader("Four models compared on the SGCC benchmark")
    if RESULTS_PATH.exists():
        st.dataframe(pd.read_csv(RESULTS_PATH), hide_index=True)
    else:
        st.info("Run  python src/sgcc_train_v2.py  to create the comparison table.")
    st.markdown(
        "- **PR-AUC** is the main score: how well real thieves are ranked near the top. "
        f"Guessing scores about {base_rate:.3f}.\n"
        "- **ROC-AUC**: the chance a random thief is ranked above a random honest customer "
        "(0.5 = guessing).\n"
        "- **Precision**: of those flagged, the share that were real thieves.\n"
        "- **Recall**: of all real thieves, the share that were flagged.\n"
        "- **F1** changes a lot with the chosen cutoff, so compare models mostly by PR-AUC.")

# ------------------------------------------------------------------ tab 4
with tab4:
    st.subheader("About and limits")
    st.markdown(
        "**What this is.** A screening prototype. It ranks customers by how unusual their "
        "electricity usage looks, so inspectors can start with the riskiest ones.\n\n"
        "**Data.** The public SGCC benchmark from China, with real theft labels. Its customer types "
        "are not stated, and it is not Indian commercial data.\n\n"
        "**What it cannot do.**\n"
        "- It cannot prove theft. Closed shops, holidays and faulty meters also look unusual.\n"
        "- Most flags are false alarms, so inspections are still needed.\n"
        "- Results on this benchmark do not carry over automatically to Indian shops.\n"
        "- There are no confirmed Indian theft labels, which is the main research gap.\n\n"
        "**Customer IDs** are anonymised codes from the dataset.")
