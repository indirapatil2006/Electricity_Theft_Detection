"""
Clean the SGCC dataset, build features per customer, and compare four models.

Data: public SGCC benchmark (China). It has REAL theft labels, but it is NOT Indian
commercial data, so say "public benchmark" whenever you quote these numbers.

Run from the project root (after python src/prepare_sgcc.py):
    python src/sgcc_train.py
"""
import os

import joblib
import numpy as np
import pandas as pd
from scipy.stats import skew
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, f1_score,
                             precision_recall_curve, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

PATH = "dataset/sgcc/data.csv"
RNG = 42
USE_MISSING_FEATURE = False   # missing readings can themselves hint at theft; off = more cautious

# ------------------------------------------------------------------ 1. load
raw = pd.read_csv(PATH)
y_all = raw["FLAG"].astype(int).to_numpy()
X = raw.drop(columns=["CONS_NO", "FLAG"])
del raw

# The file stores date columns as TEXT order (2014/1/1, 2014/1/10, 2014/1/11 ...).
# We must sort them into real calendar order, or every time-based feature is wrong.
dates = pd.to_datetime(X.columns, format="%Y/%m/%d")
X = X.iloc[:, np.argsort(dates)]
dates = dates[np.argsort(dates)]
print(f"Customers: {len(X)} | days: {X.shape[1]} | theft share: {y_all.mean():.1%}")

# ------------------------------------------------------------------ 2. clean
X = X.astype("float32")
X[X < 0] = np.nan                                   # negative use is impossible
miss_share = X.isna().mean(axis=1).to_numpy()       # remember how much was missing

X = X.interpolate(method="linear", axis=1, limit_direction="both")   # fill gaps
keep = X.notna().all(axis=1).to_numpy()
v = X.to_numpy()[keep]
y, miss_share = y_all[keep], miss_share[keep]
print(f"Dropped {int((~keep).sum())} customers with no usable readings -> {len(v)} left")

# cap extreme spikes at mean + 3 standard deviations, per customer (three-sigma rule)
cap = v.mean(axis=1, keepdims=True) + 3 * v.std(axis=1, keepdims=True)
v = np.minimum(v, cap)

# ------------------------------------------------------------------ 3. features
eps = 1e-6
mean = v.mean(axis=1)
std = v.std(axis=1)
median = np.median(v, axis=1)

n_weeks = v.shape[1] // 7
weeks = v[:, : n_weeks * 7].reshape(len(v), n_weeks, 7).mean(axis=2)     # weekly averages
week_med = np.median(weeks, axis=1)
week_change = weeks[:, 1:] / (weeks[:, :-1] + eps)                        # week-to-week ratio

dow = dates.dayofweek.to_numpy()
weekend = v[:, dow >= 5].mean(axis=1)
weekday = v[:, dow < 5].mean(axis=1)


def autocorr(a, lag):
    a = a - a.mean(axis=1, keepdims=True)
    return (a[:, lag:] * a[:, :-lag]).sum(axis=1) / ((a ** 2).sum(axis=1) + eps)


feat = pd.DataFrame({
    "mean": mean,
    "cv": std / (mean + eps),                              # how jumpy the usage is
    "max_over_mean": v.max(axis=1) / (mean + eps),
    "p10_over_median": np.percentile(v, 10, axis=1) / (median + eps),
    "p90_over_median": np.percentile(v, 90, axis=1) / (median + eps),
    "zero_share": (v <= 0.01).mean(axis=1),
    "low_day_share": (v < 0.5 * median[:, None]).mean(axis=1),
    "skew": skew(v, axis=1),
    "trend_last_vs_first_180": v[:, -180:].mean(axis=1) / (v[:, :180].mean(axis=1) + eps),
    "last_90_vs_overall": v[:, -90:].mean(axis=1) / (mean + eps),
    "last_30_vs_overall": v[:, -30:].mean(axis=1) / (mean + eps),
    "week_min_over_median": weeks.min(axis=1) / (week_med + eps),
    "low_week_share": (weeks < 0.5 * week_med[:, None]).mean(axis=1),
    "week_cv": weeks.std(axis=1) / (weeks.mean(axis=1) + eps),
    "biggest_weekly_drop": week_change.min(axis=1),
    "biggest_weekly_jump": week_change.max(axis=1),
    "weekend_over_weekday": weekend / (weekday + eps),
    "autocorr_lag1": autocorr(v, 1),
    "autocorr_lag7": autocorr(v, 7),
})
if USE_MISSING_FEATURE:
    feat["missing_share"] = miss_share
feat = feat.replace([np.inf, -np.inf], np.nan).fillna(0)
FEATURES = list(feat.columns)
print(f"Built {len(FEATURES)} features per customer")

# ------------------------------------------------------------------ 4. split
# train 56% / validation 14% (to choose the cutoff) / test 30% (never touched until the end)
X_tmp, X_te, y_tmp, y_te = train_test_split(
    feat, y, test_size=0.30, stratify=y, random_state=RNG)
X_tr, X_val, y_tr, y_val = train_test_split(
    X_tmp, y_tmp, test_size=0.20, stratify=y_tmp, random_state=RNG)
print(f"Train {len(X_tr)} | validation {len(X_val)} | test {len(X_te)} "
      f"(theft share about {y_te.mean():.1%} in each)")

# ------------------------------------------------------------------ 5. models
neg, pos = (y_tr == 0).sum(), (y_tr == 1).sum()
models = {
    "Logistic Regression": make_pipeline(
        StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000)),
    "Random Forest": RandomForestClassifier(
        n_estimators=300, min_samples_leaf=2, class_weight="balanced_subsample",
        random_state=RNG, n_jobs=-1),
    "XGBoost": XGBClassifier(
        n_estimators=300, max_depth=5, learning_rate=0.05, subsample=0.8,
        colsample_bytree=0.8, scale_pos_weight=neg / pos, eval_metric="logloss",
        tree_method="hist", random_state=RNG, n_jobs=-1),
}

scores = {}                      # model name -> (validation scores, test scores)
for name, m in models.items():
    m.fit(X_tr, y_tr)
    scores[name] = (m.predict_proba(X_val)[:, 1], m.predict_proba(X_te)[:, 1])

# Isolation Forest never sees the labels while learning what "normal" looks like.
iso = IsolationForest(n_estimators=300, contamination=float(y_tr.mean()), random_state=RNG, n_jobs=-1)
iso.fit(X_tr)
scores["Isolation Forest"] = (-iso.score_samples(X_val), -iso.score_samples(X_te))


# ------------------------------------------------------------------ 6. evaluate
def best_f1_cutoff(y_true, s):
    """Pick the cutoff with the best F1 on the validation set."""
    p, r, t = precision_recall_curve(y_true, s)
    f1 = 2 * p[:-1] * r[:-1] / (p[:-1] + r[:-1] + 1e-12)
    return t[np.argmax(f1)]


def top_k(y_true, s, share=0.10):
    """If inspectors can only visit the riskiest 10%, how many real thieves do they find?"""
    k = int(len(s) * share)
    idx = np.argsort(-s)[:k]
    hit = y_true[idx].sum()
    return hit / k, hit / y_true.sum()


rows = []
cutoffs = {}
for name, (s_val, s_te) in scores.items():
    cut = best_f1_cutoff(y_val, s_val)
    cutoffs[name] = float(cut)
    pred = (s_te >= cut).astype(int)
    p10, r10 = top_k(y_te, s_te)
    rows.append({
        "Model": name,
        "Precision": precision_score(y_te, pred),
        "Recall": recall_score(y_te, pred),
        "F1": f1_score(y_te, pred),
        "PR-AUC": average_precision_score(y_te, s_te),
        "ROC-AUC": roc_auc_score(y_te, s_te),
        "Precision@top10%": p10,
        "Recall@top10%": r10,
    })

res = pd.DataFrame(rows).round(3)
print("\nTest results on unseen customers (cutoff tuned for best F1 on validation data):")
print(res.to_string(index=False))
print(f"\nA model with no skill would score PR-AUC about {y_te.mean():.3f} (the theft share).")

os.makedirs("models", exist_ok=True)
res.to_csv("models/results_sgcc.csv", index=False)
joblib.dump({"model": models["XGBoost"], "cutoff": cutoffs["XGBoost"], "features": FEATURES},
            "models/xgboost_sgcc.joblib")

imp = pd.Series(models["XGBoost"].feature_importances_, index=FEATURES).sort_values(ascending=False)
print("\nXGBoost: most useful clues")
print(imp.head(8).round(3).to_string())
