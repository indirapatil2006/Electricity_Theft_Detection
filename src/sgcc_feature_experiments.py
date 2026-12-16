"""
Which groups of clues really help? Add one group at a time and measure.

We use 5-fold cross-validation repeated with 3 different shuffles. Cross-validation
means: split the customers into 5 parts, train on 4, test on the 1 left out, repeat so
every part gets a turn as the test set. It is more trustworthy than one single split.

The score is PR-AUC: how well the model ranks real thieves above honest customers.
A model with no skill scores about 0.085 here.

Run from the project root (takes a few minutes):
    python src/sgcc_feature_experiments.py
"""
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedKFold
from xgboost import XGBClassifier

from sgcc_features import build_groups, load_clean

v, y, miss_share, dates, _ = load_clean("dataset/sgcc/data.csv")
groups = build_groups(v, dates, miss_share)
for g in groups.values():
    g.replace([np.inf, -np.inf], np.nan, inplace=True)
    g.fillna(0, inplace=True)


def cv_score(group_names, seeds=(1, 2, 3)):
    X = pd.concat([groups[g] for g in group_names], axis=1).to_numpy()
    scores = []
    for seed in seeds:
        for tr, te in StratifiedKFold(5, shuffle=True, random_state=seed).split(X, y):
            model = XGBClassifier(
                n_estimators=200, max_depth=5, learning_rate=0.08, subsample=0.8,
                colsample_bytree=0.8, scale_pos_weight=(y == 0).sum() / (y == 1).sum(),
                eval_metric="logloss", tree_method="hist", random_state=42, n_jobs=-1)
            model.fit(X[tr], y[tr])
            scores.append(average_precision_score(y[te], model.predict_proba(X[te])[:, 1]))
    return np.mean(scores), np.std(scores) / np.sqrt(len(scores)), X.shape[1]


base_mean, base_err, n = cv_score(["basic"])
print(f"{'clue set':<28}{'PR-AUC':>8}{'± error':>9}{'clues':>7}{'gain':>9}")
print(f"{'basic (starting point)':<28}{base_mean:>8.4f}{base_err:>9.4f}{n:>7}{'':>9}")

for name in ["monthly", "window", "peer", "zeroruns", "weekday", "extra", "missing"]:
    m, e, n = cv_score(["basic", name])
    print(f"{'basic + ' + name:<28}{m:>8.4f}{e:>9.4f}{n:>7}{m - base_mean:>+9.4f}")

everything = ["basic", "monthly", "window", "peer", "zeroruns", "weekday", "extra"]
m, e, n = cv_score(everything)
print(f"{'all except missing':<28}{m:>8.4f}{e:>9.4f}{n:>7}{m - base_mean:>+9.4f}")
m, e, n = cv_score(everything + ["missing"])
print(f"{'all including missing':<28}{m:>8.4f}{e:>9.4f}{n:>7}{m - base_mean:>+9.4f}")
print("\nA gain smaller than about 2x the '± error' could just be luck.")
