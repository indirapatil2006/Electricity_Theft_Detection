"""One call that takes an uploaded table and returns validation, scores and (if labelled) metrics."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .features import build_feature_table
from .ingest import Report, prepare
from .predictor import Predictor, evaluate


@dataclass
class Analysis:
    report: Report
    table: object = None          # customer_id, score, is_suspicious, rank
    features: object = None       # the 46 clues per customer (for explanations)
    labels: object = None         # benchmark labels, only if the file had them
    metrics: object = None        # benchmark metrics (all customers in the file)
    metrics_unseen: object = None # same, only customers the model never trained on
    n_seen_in_training: int = 0
    cleaned: object = None


def analyze(df, predictor: Predictor, id_column="CONS_NO", label_column="FLAG", ignore_columns=()):
    report, cleaned = prepare(df, predictor.reference, id_column, label_column, ignore_columns)
    if cleaned is None:
        return Analysis(report)
    feat = build_feature_table(cleaned.v, cleaned.dates, cleaned.miss_share,
                               predictor.reference["typical"], predictor.features)
    score = predictor.score(feat)
    table = pd.DataFrame({"customer_id": cleaned.ids, "score": score,
                          "is_suspicious": score >= predictor.cutoff})
    table["rank"] = table["score"].rank(ascending=False, method="first").astype(int)
    seen = np.isin(cleaned.ids, predictor.reference["train_ids"])
    result = Analysis(report, table.sort_values("rank").reset_index(drop=True), feat, cleaned.y,
                      n_seen_in_training=int(seen.sum()), cleaned=cleaned)
    result.features.index = cleaned.ids
    if cleaned.y is not None:
        result.metrics = evaluate(cleaned.y, score, predictor.cutoff)
        if (~seen).sum() and 0 < cleaned.y[~seen].sum() < (~seen).sum():
            result.metrics_unseen = evaluate(cleaned.y[~seen], score[~seen], predictor.cutoff)
        if seen.any():
            report.warnings.append(
                f"{int(seen.sum()):,} of these customers were used to train or tune the model, so the "
                "metrics for the whole file look better than they really are. Use the 'unseen customers' "
                "metrics instead.")
    return result
