"""The saved SGCC reference: the 'typical customer' curve, the exact calendar, and which customers
the model was trained on. Create it once with:  python -m gridguard.ml.make_reference"""
import joblib
import numpy as np
import pandas as pd

from .. import config
from .features import sf, typical_curve

def REFERENCE_PATH():
    return config.MODELS_DIR / "sgcc_reference.joblib"


def build_reference(csv_path=None):
    csv_path = csv_path or config.SGCC_CSV
    scores_path = config.MODELS_DIR / "sgcc_scores.parquet"
    if not csv_path.exists():
        raise FileNotFoundError(f"{csv_path} not found. Run  python src/prepare_sgcc.py  first.")
    if not scores_path.exists():
        raise FileNotFoundError(f"{scores_path} not found. Run  python src/sgcc_export.py  first.")
    ids, v, y, miss_share, dates, dropped = sf.load_clean_with_ids(csv_path)
    table = pd.read_parquet(scores_path, columns=["customer_id", "split"])
    if len(table) != len(ids) or not (table["customer_id"].to_numpy() == ids).all():
        raise ValueError("The saved scores do not match the SGCC data. Re-run  python src/sgcc_export.py.")
    ref = {
        "typical": typical_curve(v),
        "dates": [d.strftime("%Y-%m-%d") for d in dates],
        "start_date": str(dates[0].date()),
        "n_days": int(len(dates)),
        "n_weeks": int(len(dates) // 7),
        "n_customers": int(len(ids)),
        "train_ids": sorted(table.loc[table["split"] != "test", "customer_id"].astype(str)),
    }
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(ref, REFERENCE_PATH())
    return ref


def load_reference():
    path = REFERENCE_PATH()
    if not path.exists():
        raise FileNotFoundError("The SGCC reference file is missing. Create it once with:  "
                                "python -m gridguard.ml.make_reference")
    return joblib.load(path)

