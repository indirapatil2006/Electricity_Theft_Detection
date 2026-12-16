"""
Turn the raw SGCC table into clues ("features") the models can learn from.

Each customer has about 1,034 daily readings. A model cannot read that raw list well,
so we summarise it into a few dozen numbers, for example "how much did usage drop
recently compared with normal?". Those numbers are the features.

Every feature only describes the customer's own history (plus, for the 'peer' group,
how it compares with the typical customer). No theft labels are used to build them.
"""
import numpy as np
import pandas as pd
from scipy.stats import kurtosis, skew

EPS = 1e-6  # tiny number added before dividing, so we never divide by zero


# ---------------------------------------------------------------- loading and cleaning
def _load(path):
    """Read data.csv, put the days in calendar order, fill gaps, cap spikes."""
    raw = pd.read_csv(path)
    ids = raw["CONS_NO"].astype(str).to_numpy()
    y = raw["FLAG"].astype(int).to_numpy()
    X = raw.drop(columns=["CONS_NO", "FLAG"])
    del raw

    # The file stores date columns in TEXT order (2014/1/1, 2014/1/10, 2014/1/11 ...).
    # Sorting them into real calendar order is essential for every time-based clue.
    dates = pd.to_datetime(X.columns, format="%Y/%m/%d")
    order = np.argsort(dates)
    X = X.iloc[:, order].astype("float32")
    dates = dates[order]

    X[X < 0] = np.nan                                    # negative usage is impossible
    miss_share = X.isna().mean(axis=1).to_numpy()        # remember how much was missing
    X = X.interpolate(method="linear", axis=1, limit_direction="both")  # fill gaps
    keep = X.notna().all(axis=1).to_numpy()              # drop customers with no data at all
    v = X.to_numpy()[keep]

    # cap huge spikes at mean + 3 standard deviations (per customer)
    cap = v.mean(axis=1, keepdims=True) + 3 * v.std(axis=1, keepdims=True)
    v = np.minimum(v, cap)
    return ids[keep], v, y[keep], miss_share[keep], dates, int((~keep).sum())


def load_clean(path):
    """Cleaned usage table, labels, missing share, dates, and how many customers were dropped."""
    _, v, y, miss_share, dates, dropped = _load(path)
    return v, y, miss_share, dates, dropped


def load_clean_with_ids(path):
    """Same as load_clean, but also returns the customer IDs (first value)."""
    return _load(path)


# ---------------------------------------------------------------- small helpers
def _autocorr(a, lag):
    """How much does a day look like the day `lag` days earlier? (-1 to 1)"""
    a = a - a.mean(axis=1, keepdims=True)
    return (a[:, lag:] * a[:, :-lag]).sum(axis=1) / ((a ** 2).sum(axis=1) + EPS)


def weekly_means(v):
    """Public name for the weekly averages (used by the dashboard export)."""
    return _weekly(v)


def _weekly(v):
    """Average every 7 days into one number: 1,034 days become 147 weeks."""
    n_weeks = v.shape[1] // 7
    return v[:, : n_weeks * 7].reshape(len(v), n_weeks, 7).mean(axis=2)


# ---------------------------------------------------------------- the seven clue groups
def basic(v, dates):
    """Overall level, jumpiness, low days/weeks, recent usage versus normal."""
    mean, std, median = v.mean(axis=1), v.std(axis=1), np.median(v, axis=1)
    W = _weekly(v)
    week_med = np.median(W, axis=1)
    week_change = W[:, 1:] / (W[:, :-1] + EPS)
    dow = dates.day_of_week.to_numpy()
    weekend, weekday = v[:, dow >= 5].mean(axis=1), v[:, dow < 5].mean(axis=1)
    return pd.DataFrame({
        "mean": mean,
        "cv": std / (mean + EPS),
        "max_over_mean": v.max(axis=1) / (mean + EPS),
        "p10_over_median": np.percentile(v, 10, axis=1) / (median + EPS),
        "p90_over_median": np.percentile(v, 90, axis=1) / (median + EPS),
        "zero_share": (v <= 0.01).mean(axis=1),
        "low_day_share": (v < 0.5 * median[:, None]).mean(axis=1),
        "skew": skew(v, axis=1),
        "trend_last_vs_first_180": v[:, -180:].mean(axis=1) / (v[:, :180].mean(axis=1) + EPS),
        "last_90_vs_overall": v[:, -90:].mean(axis=1) / (mean + EPS),
        "last_30_vs_overall": v[:, -30:].mean(axis=1) / (mean + EPS),
        "week_min_over_median": W.min(axis=1) / (week_med + EPS),
        "low_week_share": (W < 0.5 * week_med[:, None]).mean(axis=1),
        "week_cv": W.std(axis=1) / (W.mean(axis=1) + EPS),
        "biggest_weekly_drop": week_change.min(axis=1),
        "biggest_weekly_jump": week_change.max(axis=1),
        "weekend_over_weekday": weekend / (weekday + EPS),
        "autocorr_lag1": _autocorr(v, 1),
        "autocorr_lag7": _autocorr(v, 7),
    })


def monthly(v, dates):
    """Month-by-month averages: biggest monthly drop, how many very low months."""
    codes = (dates.year * 12 + dates.month).to_numpy()
    M = pd.DataFrame(v.T).groupby(codes).mean().T.to_numpy()
    Mn = M / (M.mean(axis=1, keepdims=True) + EPS)
    change = M[:, 1:] / (M[:, :-1] + EPS)
    med = np.median(M, axis=1)
    return pd.DataFrame({
        "month_min_over_mean": Mn.min(axis=1),
        "month_max_over_mean": Mn.max(axis=1),
        "month_cv": M.std(axis=1) / (M.mean(axis=1) + EPS),
        "biggest_month_drop": change.min(axis=1),
        "biggest_month_jump": change.max(axis=1),
        "low_month_share": (M < 0.6 * med[:, None]).mean(axis=1),
    })


def window_drop(v):
    """Sustained drops: compare each 4-week stretch with the 12 weeks before it."""
    W = _weekly(v)
    n = W.shape[1]
    cs = np.concatenate([np.zeros((len(W), 1)), np.cumsum(W, axis=1)], axis=1)  # running totals
    t = np.arange(12, n - 4 + 1)
    before = (cs[:, t] - cs[:, t - 12]) / 12
    after = (cs[:, t + 4] - cs[:, t]) / 4
    ratio = after / (before + EPS)
    return pd.DataFrame({
        "min_4w_vs_prev12w": ratio.min(axis=1),
        "share_4w_below_60pct": (ratio < 0.6).mean(axis=1),
        "max_4w_vs_prev12w": ratio.max(axis=1),
    })


def peer(v):
    """Compare each customer's weekly pattern with the typical customer's pattern.
    (Uses no labels. It only needs the usage of all customers.)"""
    W = _weekly(v)
    Wn = W / (np.median(W, axis=1, keepdims=True) + EPS)   # each customer relative to own normal
    typical = np.median(Wn, axis=0)                        # the typical week-by-week curve
    Wc, tc = Wn - Wn.mean(axis=1, keepdims=True), typical - typical.mean()
    corr = (Wc * tc).sum(axis=1) / (np.sqrt((Wc ** 2).sum(axis=1)) * np.sqrt((tc ** 2).sum()) + EPS)
    return pd.DataFrame({
        "peer_corr": corr,
        "peer_abs_dev": np.abs(Wn - typical).mean(axis=1),
        "peer_last13_ratio": Wn[:, -13:].mean(axis=1) / (typical[-13:].mean() + EPS),
        "peer_last4_ratio": Wn[:, -4:].mean(axis=1) / (typical[-4:].mean() + EPS),
    })


def zero_runs(v):
    """Streaks of zero usage: longest streak, number of streaks, streak at the very end."""
    zero = v <= 0.01
    run = np.zeros(len(v), dtype=np.int32)
    longest = np.zeros(len(v), dtype=np.int32)
    n_runs = np.zeros(len(v), dtype=np.int32)
    previous = np.zeros(len(v), dtype=bool)
    for t in range(v.shape[1]):
        z = zero[:, t]
        run = (run + 1) * z
        longest = np.maximum(longest, run)
        n_runs += z & ~previous
        previous = z
    return pd.DataFrame({"longest_zero_run": longest, "n_zero_runs": n_runs,
                         "trailing_zero_run": run})


def weekday_profile(v, dates):
    """Average usage on each weekday divided by the overall average."""
    dow = dates.day_of_week.to_numpy()
    mean = v.mean(axis=1) + EPS
    return pd.DataFrame({f"dow{k}_ratio": v[:, dow == k].mean(axis=1) / mean for k in range(7)})


def extra_stats(v):
    """A few more shape statistics."""
    median = np.median(v, axis=1) + EPS
    return pd.DataFrame({
        "p25_over_median": np.percentile(v, 25, axis=1) / median,
        "p75_over_median": np.percentile(v, 75, axis=1) / median,
        "kurtosis": kurtosis(v, axis=1),
        "mean_abs_diff_over_mean": np.abs(np.diff(v, axis=1)).mean(axis=1) / (v.mean(axis=1) + EPS),
    })


# ---------------------------------------------------------------- put it together
def build_groups(v, dates, miss_share):
    """Return every clue group as its own table (used by the experiments script)."""
    return {
        "basic": basic(v, dates),
        "monthly": monthly(v, dates),
        "window": window_drop(v),
        "peer": peer(v),
        "zeroruns": zero_runs(v),
        "weekday": weekday_profile(v, dates),
        "extra": extra_stats(v),
        "missing": pd.DataFrame({"missing_share": miss_share}),
    }


def build_features(v, dates, miss_share, use_missing=False):
    """All clue groups joined into one table. 'missing' is optional (see sgcc_train.py)."""
    groups = build_groups(v, dates, miss_share)
    if not use_missing:
        groups.pop("missing")
    feat = pd.concat(groups.values(), axis=1)
    return feat.replace([np.inf, -np.inf], np.nan).fillna(0)
