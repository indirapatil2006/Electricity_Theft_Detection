"""
Prepare everything the dashboard needs.

It trains the XGBoost model (same settings and same train/validation/test split as
sgcc_train_v2.py), scores EVERY customer, and saves:
    models/sgcc_scores.parquet   one row per customer: ID, split, true label, score, clues
    models/sgcc_weekly.npy       weekly average usage per customer (for the usage chart)
    models/xgboost_sgcc.joblib   the trained model, cutoff and clue names

Run from the project root (takes about 1-2 minutes):
    python src/sgcc_export.py
"""
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

from sgcc_features import build_features, load_clean_with_ids, weekly_means

PATH = "dataset/sgcc/data.csv"
RNG = 42

ids, v, y, miss_share, dates, dropped = load_clean_with_ids(PATH)
feat = build_features(v, dates, miss_share, use_missing=False)
FEATURES = list(feat.columns)
print(f"{len(ids)} customers, {len(FEATURES)} clues")

# Same split as sgcc_train_v2.py: 56% train / 14% validation / 30% test.
# We also carry the row numbers so we can remember which customer landed where.
idx = np.arange(len(feat))
X_tmp, X_te, y_tmp, y_te, i_tmp, i_te = train_test_split(
    feat, y, idx, test_size=0.30, stratify=y, random_state=RNG)
X_tr, X_val, y_tr, y_val, i_tr, i_val = train_test_split(
    X_tmp, y_tmp, i_tmp, test_size=0.20, stratify=y_tmp, random_state=RNG)

model = XGBClassifier(
    n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.8,
    colsample_bytree=0.8, eval_metric="logloss", tree_method="hist",
    random_state=RNG, n_jobs=-1)
model.fit(X_tr, y_tr)

# choose the cutoff with the best F1 on the validation customers
p, r, t = precision_recall_curve(y_val, model.predict_proba(X_val)[:, 1])
f1 = 2 * p[:-1] * r[:-1] / (p[:-1] + r[:-1] + 1e-12)
cutoff = float(t[np.argmax(f1)])

split = np.empty(len(feat), dtype=object)
split[i_tr], split[i_val], split[i_te] = "train", "validation", "test"

table = feat.copy()
table.insert(0, "score", model.predict_proba(feat)[:, 1])
table.insert(0, "true_flag", y)
table.insert(0, "split", split)
table.insert(0, "customer_id", ids)

os.makedirs("models", exist_ok=True)
table.to_parquet("models/sgcc_scores.parquet", index=False)
np.save("models/sgcc_weekly.npy", weekly_means(v).astype("float32"))
joblib.dump({"model": model, "cutoff": cutoff, "features": FEATURES,
             "start_date": str(dates[0].date())}, "models/xgboost_sgcc.joblib")

test = table[table["split"] == "test"]
print(f"Saved scores for {len(table)} customers ({len(test)} are unseen test customers).")
print(f"Cutoff chosen on validation data: {cutoff:.3f}")
