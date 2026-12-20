"""Read an uploaded electricity file, check it carefully, and clean it exactly like the training data.

An uploaded file must look like the SGCC table: one row per customer, one column per day, with the
SAME calendar the model was trained on. If it does not, we say exactly what is wrong instead of
producing scores that look real but are not.
"""
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config


class UploadError(Exception):
    """The file could not be read at all."""


@dataclass
class Report:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    info: dict = field(default_factory=dict)

    @property
    def ok(self):
        return not self.errors


@dataclass
class Cleaned:
    ids: np.ndarray
    v: np.ndarray                 # customers x days, cleaned like the training data
    y: object                     # 0/1 labels, or None for an unlabelled file
    miss_share: np.ndarray
    dates: pd.DatetimeIndex
    dropped_ids: list


def check_size(n_bytes):
    if n_bytes > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise UploadError(f"The file is larger than {config.MAX_UPLOAD_MB} MB.")


def read_table(source, filename):
    """Read CSV, XLSX or XLS into a table."""
    ext = Path(filename).suffix.lower()
    try:
        if ext == ".csv":
            return pd.read_csv(source)
        if ext == ".xlsx":
            return pd.read_excel(source, engine="openpyxl")
        if ext == ".xls":
            return pd.read_excel(source, engine="xlrd")
    except ImportError:
        raise UploadError("Reading .xlsx files needs the 'openpyxl' package and .xls needs 'xlrd'. "
                          "Install it with pip, or upload a CSV file instead.")
    except Exception as problem:     # unreadable or damaged file
        raise UploadError(f"The file could not be read ({type(problem).__name__}). "
                          "Check that it is a real, undamaged table.") from problem
    raise UploadError("Unsupported file type. Please upload a .csv, .xlsx or .xls file.")


def _parse_dates(columns):
    """Turn the column names into dates, or return None if they are not all dates."""
    names = [str(c).strip() for c in columns]
    for fmt, cut in (("%Y/%m/%d", None), ("%Y-%m-%d", 10)):
        text = pd.Series([n[:cut] if cut else n for n in names])
        parsed = pd.to_datetime(text, format=fmt, errors="coerce")
        if parsed.notna().all():
            return pd.DatetimeIndex(parsed)
    return None


def prepare(df, reference, id_column="CONS_NO", label_column="FLAG", ignore_columns=()):
    """Check the table. Returns (Report, Cleaned). Cleaned is None when there are errors.
    ignore_columns: extra columns to leave out on purpose (for example a label you want to treat as unknown)."""
    rep = Report()
    df = df.copy()
    df.columns = [c.strip() if isinstance(c, str) else c for c in df.columns]

    if id_column not in df.columns:
        rep.errors.append(f"The customer ID column '{id_column}' was not found. "
                          f"Columns found start with: {', '.join(map(str, df.columns[:5]))}.")
        return rep, None
    has_labels = bool(label_column) and label_column in df.columns
    skip = {c.strip() if isinstance(c, str) else c for c in ignore_columns}
    value_cols = [c for c in df.columns if c != id_column and c not in skip and not (has_labels and c == label_column)]
    rep.info.update(n_rows=len(df), has_labels=has_labels, n_day_columns=len(value_cols))
    if len(df) == 0:
        rep.errors.append("The file has no customer rows.")

    # ---- the calendar must match the one the model was trained on
    dates = _parse_dates(value_cols)
    if dates is None:
        bad = [str(c) for c in value_cols if pd.isna(pd.to_datetime(str(c).strip(), format="%Y/%m/%d", errors="coerce"))
               and pd.isna(pd.to_datetime(str(c).strip()[:10], format="%Y-%m-%d", errors="coerce"))]
        rep.errors.append("These column names are not dates (expected like 2014/1/1): "
                          + ", ".join(bad[:5]) + (" ..." if len(bad) > 5 else ""))
    else:
        if dates.duplicated().any():
            rep.errors.append("Some day columns appear more than once.")
        expected = set(reference["dates"])
        got = {d.strftime("%Y-%m-%d") for d in dates}
        if got != expected:
            first, last = reference["dates"][0], reference["dates"][-1]
            rep.errors.append(
                f"The model needs exactly the SGCC calendar: {reference['n_days']:,} daily columns from {first} "
                f"to {last}. This file has {len(got):,} days from {min(got)} to {max(got)} "
                f"({len(expected - got):,} expected days missing, {len(got - expected):,} not expected). "
                "Usage clues such as 'last 30 days' and the weekly pattern depend on this calendar, so "
                "data from other dates would need the model to be retrained.")

    # ---- customer IDs
    ids = df[id_column].astype(str).str.strip()
    if ids.eq("").any() or df[id_column].isna().any():
        rep.errors.append("Some customers have an empty ID.")
    dup = ids[ids.duplicated(keep=False)]
    if len(dup):
        rep.errors.append(f"{dup.nunique():,} customer IDs appear more than once, for example: "
                          + ", ".join(dup.unique()[:3]) + ". Each customer must have one row.")

    # ---- labels (optional)
    y = None
    if has_labels:
        lab = pd.to_numeric(df[label_column], errors="coerce")
        if lab.isna().any() or not lab.isin([0, 1]).all():
            rep.errors.append(f"The label column '{label_column}' must contain only 0 (normal) and 1 (theft).")
        else:
            y = lab.astype(int).to_numpy()
    else:
        rep.warnings.append("No label column found, so the actual theft status is unknown. Scores will be shown, "
                            "but precision, recall and F1 cannot be calculated.")

    # ---- usage values must be numbers
    values = df[value_cols]
    if not all(pd.api.types.is_numeric_dtype(t) for t in values.dtypes):
        converted = values.apply(pd.to_numeric, errors="coerce")
        invalid = int((values.notna() & converted.isna()).to_numpy().sum())
        if invalid:
            rep.errors.append(f"{invalid:,} usage cells contain text instead of numbers.")
        values = converted
    if rep.errors:
        return rep, None

    negative = int((values < 0).to_numpy().sum())
    if negative:
        rep.warnings.append(f"{negative:,} negative readings were treated as missing (impossible usage), as in training.")
    miss = values.isna().mean().mean()
    rep.info["missing_share"] = float(miss)
    if miss > 0.5:
        rep.warnings.append(f"{miss:.0%} of all readings are missing. Scores for such data are unreliable.")

    # ---- clean exactly like sgcc_features._load (same steps, same order)
    order = np.argsort(dates)
    X = values.iloc[:, order].astype("float32")
    dates = dates[order]
    X[X < 0] = np.nan
    miss_share = X.isna().mean(axis=1).to_numpy()
    X = X.interpolate(method="linear", axis=1, limit_direction="both")
    keep = X.notna().all(axis=1).to_numpy()
    v = X.to_numpy()[keep]
    cap = v.mean(axis=1, keepdims=True) + 3 * v.std(axis=1, keepdims=True)
    v = np.minimum(v, cap)

    id_arr = df[id_column].astype(str).to_numpy()          # same as the original loader
    dropped = list(id_arr[~keep])
    if dropped:
        rep.warnings.append(f"{len(dropped):,} customers had no usable readings and were left out.")
    rep.info["n_customers"] = int(keep.sum())
    return rep, Cleaned(id_arr[keep], v, None if y is None else y[keep], miss_share[keep], dates, dropped)
