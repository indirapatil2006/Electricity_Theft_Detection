"""
Do holiday clues help? Compares three clue sets with 5-fold cross-validation (repeated 3 times),
using PR-AUC as the score:
  1. the 46 base clues
  2. 46 + 5 Chinese-calendar holiday clues (Spring Festival)
  3. 46 + 5 Indian-calendar holiday clues (Holi, Diwali)  <- a control test on Chinese data

Run from the project root:   python src/sgcc_holiday_experiment.py
It does not change any of your existing files. It takes about 10 to 15 minutes.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedKFold
from xgboost import XGBClassifier

from sgcc_features import build_features, load_clean
from sgcc_holiday import holiday_clues

ROOT = Path(__file__).resolve().parent.parent
v, y, miss_share, dates, dropped = load_clean(ROOT / "dataset" / "sgcc" / "data.csv")
base = build_features(v, dates, miss_share, use_missing=False)


def clues(calendar):
    h = holiday_clues(v, dates, calendar).replace([np.inf, -np.inf], np.nan).fillna(0)
    return pd.concat([base, h], axis=1)


sets = {"base clues": base, "+ China holidays": clues("china"), "+ India holidays": clues("india")}
print(f"{len(y)} customers | {base.shape[1]} base clues")


def score(X, seed):
    out = []
    for train, test in StratifiedKFold(5, shuffle=True, random_state=seed).split(X, y):
        model = XGBClassifier(n_estimators=300, learning_rate=0.05, max_depth=4, subsample=0.8,
                              colsample_bytree=0.8, eval_metric="logloss", n_jobs=-1, random_state=seed)
        model.fit(X.iloc[train], y[train])
        out.append(average_precision_score(y[test], model.predict_proba(X.iloc[test])[:, 1]))
    return out


results = {name: [] for name in sets}
for seed in (0, 1, 2):
    for name, X in sets.items():
        results[name] += score(X, seed)
    print(f"finished repeat {seed + 1} of 3")

ref = np.array(results["base clues"])
print("\nPR-AUC (higher is better; noise is about 0.004 to 0.008)")
for name, r in results.items():
    r = np.array(r)
    gain = r - ref
    extra = "" if name == "base clues" else f"   gain {gain.mean():+.3f} (better in {int((gain > 0).sum())} of {len(gain)} folds)"
    print(f"{name:18s} {r.mean():.3f}{extra}")
