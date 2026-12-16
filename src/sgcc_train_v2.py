"""
Compare four models on the SGCC benchmark, using the improved clue set.

Data: public SGCC benchmark (China). REAL theft labels, but NOT confirmed Indian
commercial data. Say "public benchmark" whenever you quote these numbers.

Run from the project root:
    python src/sgcc_train_v2.py
"""
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, f1_score,
                             precision_recall_curve, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from sgcc_features import build_features, load_clean

PATH = "dataset/sgcc/data.csv"
RNG = 42
# "missing_share" = how many readings were missing. It boosts scores, but it may reflect
# how the dataset was assembled rather than theft itself. Keep False for the main result.
USE_MISSING_FEATURE = False

# ------------------------------------------------------------------ 1. load + clues
v, y, miss_share, dates, dropped = load_clean(PATH)
print(f"Customers: {len(v) + dropped} | dropped {dropped} with no readings | "
      f"days: {v.shape[1]} | theft share: {y.mean():.1%}")

feat = build_features(v, dates, miss_share, use_missing=USE_MISSING_FEATURE)
FEATURES = list(feat.columns)
print(f"Built {len(FEATURES)} clues per customer (missing-share clue: {USE_MISSING_FEATURE})")

# ------------------------------------------------------------------ 2. split
# train 56% / validation 14% (to choose the cutoff) / test 30% (kept untouched until the end)
X_tmp, X_te, y_tmp, y_te = train_test_split(feat, y, test_size=0.30, stratify=y, random_state=RNG)
X_tr, X_val, y_tr, y_val = train_test_split(X_tmp, y_tmp, test_size=0.20, stratify=y_tmp, random_state=RNG)
print(f"Train {len(X_tr)} | validation {len(X_val)} | test {len(X_te)}")

# ------------------------------------------------------------------ 3. models
models = {
    "Logistic Regression": make_pipeline(
        StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=3000)),
    "Random Forest": RandomForestClassifier(
        n_estimators=300, min_samples_leaf=2, class_weight="balanced_subsample",
        random_state=RNG, n_jobs=-1),
    "XGBoost": XGBClassifier(
        n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.8,
        colsample_bytree=0.8, eval_metric="logloss", tree_method="hist",
        random_state=RNG, n_jobs=-1),
}

scores = {}   # model name -> (validation scores, test scores). Higher = more suspicious.
for name, m in models.items():
    m.fit(X_tr, y_tr)
    scores[name] = (m.predict_proba(X_val)[:, 1], m.predict_proba(X_te)[:, 1])

# Isolation Forest never sees the labels while learning what "normal" looks like.
iso = IsolationForest(n_estimators=300, contamination=float(y_tr.mean()),
                      random_state=RNG, n_jobs=-1)
iso.fit(X_tr)
scores["Isolation Forest"] = (-iso.score_samples(X_val), -iso.score_samples(X_te))


# ------------------------------------------------------------------ 4. evaluate
def best_f1_cutoff(y_true, s):
    """Pick the cutoff with the best F1 on the validation data."""
    p, r, t = precision_recall_curve(y_true, s)
    f1 = 2 * p[:-1] * r[:-1] / (p[:-1] + r[:-1] + 1e-12)
    return t[np.argmax(f1)]


def top_share(y_true, s, share=0.10):
    """If inspectors can visit only the riskiest 10%, how many real thieves do they find?"""
    k = int(len(s) * share)
    hits = y_true[np.argsort(-s)[:k]].sum()
    return hits / k, hits / y_true.sum()


rows, cutoffs = [], {}
for name, (s_val, s_te) in scores.items():
    cut = best_f1_cutoff(y_val, s_val)
    cutoffs[name] = float(cut)
    pred = (s_te >= cut).astype(int)
    p10, r10 = top_share(y_te, s_te)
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
print("Small differences (about 0.01-0.02) between models are within normal noise.")

os.makedirs("models", exist_ok=True)
res.to_csv("models/results_sgcc_v2.csv", index=False)
joblib.dump({"model": models["XGBoost"], "cutoff": cutoffs["XGBoost"], "features": FEATURES},
            "models/xgboost_sgcc.joblib")

imp = pd.Series(models["XGBoost"].feature_importances_, index=FEATURES).sort_values(ascending=False)
print("\nXGBoost: most useful clues")
print(imp.head(10).round(3).to_string())
