"""Shows one saved analysis run: summary, ranked customers, customer detail and (for analysts) benchmark metrics."""
import pandas as pd
import streamlit as st

from .. import components as ui
from .. import datasets, permissions
from ..ml.reference import load_reference
from ..ui_extra import inspected_banner


def _pct(x):
    return "n/a" if x is None else f"{x:.1%}"


def show_run(con, emp, run_id, key):
    info = datasets.run_info(con, run_id)
    if not info:
        return ui.empty_state("Analysis not found", "This analysis may have been removed.")
    res = datasets.run_results(con, run_id)
    n, n_susp = len(res), int(res["is_suspicious"].sum())
    theme = emp["theme"]

    st.markdown(f"#### {info['dataset']}")
    st.caption(f"Analysis #{run_id} · {info['run_at']} · run by {info['run_by']} · {info['file_name']}")
    ui.card_row([("Customers analysed", f"{n:,}", f"{info['n_days']:,} days of usage from {info['start_date']}", "primary"),
                 ("Suspicious predictions", f"{n_susp:,}", f"score at least {info['cutoff']:.3f}", "warn"),
                 ("Normal predictions", f"{n - n_susp:,}", "below the cutoff", "good"),
                 ("Share flagged", _pct(n_susp / n if n else 0), "of customers in this file", "primary")])
    st.write("")
    st.markdown('<div class="gg-note"><b>Please note:</b> a suspicious prediction is a usage pattern that deserves an '
                "inspection, not proof of theft. The model was trained on SGCC data from China, so predictions for "
                "other regions, including India, need validation with local labelled data before operational use.</div>",
                unsafe_allow_html=True)
    st.write("")

    can_see_labels = permissions.can(emp["role"], "view_benchmark_labels")
    names = ["Ranked customers", "Customer detail"] + (["Benchmark evaluation"] if can_see_labels else [])
    tabs = st.tabs(names)

    # ---------------------------------------------------------------- ranked list
    with tabs[0]:
        only = st.checkbox("Show only suspicious customers", value=True, key=f"{key}_only")
        pool = res[res["is_suspicious"]] if only else res
        top = st.slider("How many customers to show", 10, 500, 50, step=10, key=f"{key}_top")
        shown = pool.head(top)[["rank", "customer_id", "score", "is_suspicious"]].copy()
        shown["score"] = shown["score"].round(3)
        shown["is_suspicious"] = shown["is_suspicious"].map({True: "Suspicious", False: "Normal"})
        ui.html_table(shown.rename(columns={"rank": "Rank", "customer_id": "Customer ID", "score": "Suspicion score",
                                            "is_suspicious": "Prediction"}),
                      "No customers to show", "Nothing matches this view.")
        st.caption(f"Showing {len(shown):,} of {len(pool):,}. The download below holds every customer.")
        export = res[["rank", "customer_id", "score", "is_suspicious"]].copy()
        export["prediction"] = export.pop("is_suspicious").map({True: "Suspicious", False: "Normal"})
        export["dataset_id"], export["analysis_id"] = info["dataset_id"], run_id
        st.download_button("Download all results (CSV)", export.to_csv(index=False),
                           file_name=f"gridguard_analysis_{run_id}.csv", mime="text/csv", key=f"{key}_dl")

    # ---------------------------------------------------------------- one customer
    with tabs[1]:
        find = st.text_input("Find a customer by ID (any part of it)", key=f"{key}_find")
        pool = (res[res["customer_id"].str.contains(find.strip(), case=False, regex=False)]
                if find.strip() else res[res["is_suspicious"]]).head(300)
        if pool.empty:
            ui.empty_state("No customer to show", "No customer matches this search." if find.strip()
                           else "This analysis has no suspicious customers.")
        else:
            options = {int(r.customer_pk): f"#{r.rank} · {r.customer_id[:12]}… · score {r.score:.3f}"
                       for r in pool.itertuples()}
            pick = st.selectbox("Customer", list(options), format_func=lambda k: options[k], key=f"{key}_pick")
            row = res[res["customer_pk"] == pick].iloc[0]
            ui.card_row([("Suspicion score", f"{row['score']:.3f}", "0 = normal, 1 = very unusual", "warn"),
                         ("Rank", f"#{int(row['rank'])} of {n:,}", "1 = most suspicious", "primary"),
                         ("Prediction", "Suspicious" if row["is_suspicious"] else "Normal", "not proof of theft",
                          "warn" if row["is_suspicious"] else "good")])
            st.write("")
            st.caption(f"Customer ID: {row['customer_id']}")
            inspected_banner(con, emp, customer_pk=int(pick))
            series = datasets.series_for(con, run_id, pick)
            ui.section("Weekly usage")
            if series is None:
                ui.empty_state("No usage stored", "This analysis has no stored usage for this customer.")
            else:
                ui.line(series, "Week", "Average daily usage (kWh)", theme)
                st.caption("Long stretches well below the usual level are what many theft patterns look like. "
                           "Closed shops, holidays and broken meters can look the same.")
            ui.section("What pushed the score")
            expl = datasets.explanation_for(con, run_id, pick)
            if expl:
                ui.html_table(pd.DataFrame({"Clue": [e["name"] for e in expl],
                                            "This customer's value": [f"{e['value']:.2f}" for e in expl],
                                            "Effect": [e["effect"] for e in expl],
                                            "Strength": [f"{e['strength']:.2f}" for e in expl]}))
                st.caption("These are the clues that moved the model's score the most. They do not prove theft "
                           "and do not say why the customer behaves this way.")
            else:
                st.info("Explanations are saved for suspicious customers only.")

    # ---------------------------------------------------------------- benchmark (analysts and admins only)
    if can_see_labels:
        with tabs[2]:
            if not info["has_labels"]:
                st.info("This file has no label column, so the actual theft status is unknown. Precision, recall, "
                        "F1 and the confusion matrix cannot be calculated. That is expected for real operational data.")
            else:
                try:
                    m = datasets.run_metrics(con, emp, run_id, load_reference())
                except FileNotFoundError as problem:
                    return st.error(str(problem))
                st.markdown('<div class="gg-note">These numbers compare the model with the <b>labels in the uploaded '
                            "file</b>. They show how well the model works on a benchmark. They are not field "
                            "inspection results.</div>", unsafe_allow_html=True)
                st.write("")
                u = m["unseen"]
                if m["n_seen"]:
                    st.warning(f"{m['n_seen']:,} of the {n:,} customers were used to train or tune the model. "
                               "Their scores look unrealistically good, so the honest numbers below use only "
                               "customers the model has never seen.")
                if not u:
                    st.info("Every customer in this file was seen in training, or too few unseen customers have "
                            "theft labels, so an honest evaluation is not possible.")
                else:
                    ui.section(f"Customers the model has never seen ({u['n']:,}, of which {u['n_thieves']:,} thieves)")
                    ui.card_row([("PR-AUC", f"{u['pr_auc']:.3f}", f"guessing scores about {u['base_rate']:.3f}", "primary"),
                                 ("ROC-AUC", f"{u['roc_auc']:.3f}", "0.5 = guessing", "primary"),
                                 ("Precision", _pct(u["precision"]), "flags that were thieves", "primary"),
                                 ("Recall", _pct(u["recall"]), "thieves that were flagged", "good"),
                                 ("F1", f"{u['f1']:.3f}", "balance of the two", "primary")])
                    st.write("")
                    c = u["confusion"]
                    ui.section("Confusion matrix (unseen customers)")
                    ui.html_table(pd.DataFrame({
                        "": ["Actually normal", "Actually theft"],
                        "Predicted normal": [f"{c['true_negative']:,}", f"{c['false_negative']:,}"],
                        "Predicted suspicious": [f"{c['false_positive']:,}", f"{c['true_positive']:,}"]}))
                    st.caption(f"If inspectors visit only the riskiest 10%, they find {_pct(u['recall_at_top10pct'])} of the "
                               f"thieves, and {_pct(u['precision_at_top10pct'])} of the visits are real thieves.")
                with st.expander("Whole file, including customers the model trained on (too optimistic)"):
                    a = m["all"]
                    st.write(f"PR-AUC {a['pr_auc']:.3f} · ROC-AUC {a['roc_auc']:.3f} · precision {_pct(a['precision'])} · "
                             f"recall {_pct(a['recall'])} · F1 {a['f1']:.3f}")
