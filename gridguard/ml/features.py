"""Builds the 46 clues for uploaded data using YOUR original code in src/sgcc_features.py (unchanged).

The only difference from training: the 4 'peer' clues compare each customer with the typical
customer. During training that typical curve came from all 42,367 SGCC customers. For an upload we
must reuse that SAVED curve, otherwise the clues (and the scores) would change with the size of the
uploaded file. Everything else is the original code.
"""
import sys

import numpy as np
import pandas as pd

from .. import config

if str(config.SRC_DIR) not in sys.path:
    sys.path.insert(0, str(config.SRC_DIR))
import sgcc_features as sf   # noqa: E402  (the project's original feature code)

EPS = sf.EPS


def typical_curve(v):
    """The 'typical customer' weekly curve, exactly as sf.peer() works it out."""
    W = sf._weekly(v)
    Wn = W / (np.median(W, axis=1, keepdims=True) + EPS)
    return np.median(Wn, axis=0)


def peer_with_reference(v, typical):
    """Same maths as sf.peer(), but with a given typical curve instead of one worked out from v."""
    W = sf._weekly(v)
    if W.shape[1] != len(typical):
        raise ValueError(f"The data has {W.shape[1]} weeks but the saved reference has {len(typical)}.")
    Wn = W / (np.median(W, axis=1, keepdims=True) + EPS)
    Wc, tc = Wn - Wn.mean(axis=1, keepdims=True), typical - typical.mean()
    corr = (Wc * tc).sum(axis=1) / (np.sqrt((Wc ** 2).sum(axis=1)) * np.sqrt((tc ** 2).sum()) + EPS)
    return pd.DataFrame({
        "peer_corr": corr,
        "peer_abs_dev": np.abs(Wn - typical).mean(axis=1),
        "peer_last13_ratio": Wn[:, -13:].mean(axis=1) / (typical[-13:].mean() + EPS),
        "peer_last4_ratio": Wn[:, -4:].mean(axis=1) / (typical[-4:].mean() + EPS),
    })


def build_feature_table(v, dates, miss_share, typical, feature_names):
    """The 46 clues in the exact order the saved model expects."""
    groups = sf.build_groups(v, dates, miss_share)
    groups["peer"] = peer_with_reference(v, typical)
    groups.pop("missing")                       # the model was trained without the missing-share clue
    feat = pd.concat(groups.values(), axis=1).replace([np.inf, -np.inf], np.nan).fillna(0)
    if set(feat.columns) != set(feature_names):
        raise ValueError("The clues built from your code do not match the clues the saved model was "
                         "trained on. Re-run  python src/sgcc_export.py  to retrain.")
    return feat[list(feature_names)]
