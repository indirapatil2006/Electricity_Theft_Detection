"""Check that the new upload pipeline gives the SAME scores as your original export.

    python -m gridguard.ml.verify

It scores the whole SGCC file through the new pipeline and compares every clue and every score with
models/sgcc_scores.parquet (made by src/sgcc_export.py). The difference should be zero.
"""
import numpy as np
import pandas as pd

from .. import config
from .analyze import analyze
from .ingest import read_table
from .predictor import Predictor


def main():
    predictor = Predictor()
    result = analyze(read_table(config.SGCC_CSV, "data.csv"), predictor)
    saved = pd.read_parquet(config.MODELS_DIR / "sgcc_scores.parquet").set_index("customer_id")
    new = result.table.set_index("customer_id")
    same_customers = new.index.equals(saved.index) or set(new.index) == set(saved.index)
    new = new.loc[saved.index]
    score_gap = float(np.abs(new["score"].to_numpy() - saved["score"].to_numpy()).max())
    feat_gap = float(np.abs(result.features.loc[saved.index, predictor.features].to_numpy()
                            - saved[predictor.features].to_numpy()).max())
    print(f"Customers: {len(new):,} (same customers as the export: {same_customers})")
    print(f"Biggest difference in any clue : {feat_gap:.2e}")
    print(f"Biggest difference in any score: {score_gap:.2e}")
    print("RESULT:", "PASS - the new pipeline matches your original one." if score_gap < 1e-6 and feat_gap < 1e-6
          else "DIFFERENT - send this output to be checked.")


if __name__ == "__main__":
    main()
