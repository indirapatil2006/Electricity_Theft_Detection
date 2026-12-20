"""Load the saved XGBoost model and score customers. It never retrains and never invents scores."""
import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score)

from .. import config
from .names import NAMES
from .reference import load_reference


class ModelNotReady(Exception):
    """The model files are missing or do not match each other."""


class Predictor:
    def __init__(self):
        path = config.MODELS_DIR / "xgboost_sgcc.joblib"
        if not path.exists():
            raise ModelNotReady("The trained model was not found. Create it with:  python src/sgcc_export.py")
        try:
            self.bundle = joblib.load(path)
            self.reference = load_reference()
        except FileNotFoundError as problem:
            raise ModelNotReady(str(problem)) from problem
        self.model = self.bundle["model"]
        self.features = list(self.bundle["features"])
        self.cutoff = float(self.bundle["cutoff"])
        if self.bundle["start_date"] != self.reference["start_date"]:
            raise ModelNotReady("The model and the reference were made from different data. "
                                "Re-run  python src/sgcc_export.py  and  python -m gridguard.ml.make_reference.")

    def score(self, feat):
        """Suspicion scores (0 to 1), one per row. Columns must be exactly the model's clues."""
        if list(feat.columns) != self.features:
            raise ModelNotReady("The clue columns do not match the saved model.")
        return self.model.predict_proba(feat)[:, 1]

    def explain(self, feat_row, top=6):
        """Which clues moved this customer's score the most (not proof of theft)."""
        row = feat_row[self.features].astype(float).to_frame().T
        contrib = self.model.get_booster().predict(xgb.DMatrix(row), pred_contribs=True)[0][:-1]
        out = pd.DataFrame({
            "clue": self.features,
            "name": [NAMES.get(f, f) for f in self.features],
            "value": [float(feat_row[f]) for f in self.features],
            "effect": np.where(contrib > 0, "raises suspicion", "lowers suspicion"),
            "strength": np.abs(contrib),
        })
        return out.sort_values("strength", ascending=False).head(top).reset_index(drop=True)

    def explain_many(self, feat, top=6):
        """For every row: the clues that moved the score the most, as a list of small dictionaries."""
        X = feat[self.features].astype(float)
        contrib = self.model.get_booster().predict(xgb.DMatrix(X), pred_contribs=True)[:, :-1]
        order = np.argsort(-np.abs(contrib), axis=1)[:, :top]
        out = []
        for r in range(len(X)):
            out.append([{"clue": self.features[j], "name": NAMES.get(self.features[j], self.features[j]),
                         "value": round(float(X.iat[r, j]), 4),
                         "effect": "raises suspicion" if contrib[r, j] > 0 else "lowers suspicion",
                         "strength": round(float(abs(contrib[r, j])), 4)} for j in order[r]])
        return out


def evaluate(y, score, cutoff):
    """Benchmark metrics. Only meaningful when real labels exist."""
    y = np.asarray(y)
    n = len(y)
    pred = score >= cutoff
    k = max(1, int(n * 0.10))
    top = np.argsort(-score)[:k]
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    both_classes = 0 < y.sum() < n
    return {
        "n": n, "n_thieves": int(y.sum()), "base_rate": float(y.mean()),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "pr_auc": float(average_precision_score(y, score)) if both_classes else None,
        "roc_auc": float(roc_auc_score(y, score)) if both_classes else None,
        "confusion": {"true_negative": int(tn), "false_positive": int(fp),
                      "false_negative": int(fn), "true_positive": int(tp)},
        "precision_at_top10pct": float(y[top].mean()),
        "recall_at_top10pct": float(y[top].sum() / y.sum()) if y.sum() else None,
    }
