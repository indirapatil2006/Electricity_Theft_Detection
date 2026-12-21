"""Every number on the dashboard is calculated here from the database. Nothing is typed in by hand."""
import numpy as np
import pandas as pd

from . import config

# The newest score of each customer, ignoring datasets that were removed (hidden).
LATEST_PREDICTION = """
    WITH latest AS (SELECT p.customer_id, MAX(p.prediction_id) AS pid FROM predictions p
                    JOIN analysis_runs r ON r.run_id = p.run_id AND r.status = 'completed'
                    JOIN datasets d ON d.dataset_id = r.dataset_id AND d.is_archived = 0
                    GROUP BY p.customer_id)
    SELECT p.* FROM latest l JOIN predictions p ON p.prediction_id = l.pid
"""


def benchmark_counts():
    """Suspicious / normal counts for the SGCC benchmark (unseen test customers), or None if its files are missing."""
    try:
        import joblib
        scores = pd.read_parquet(config.MODELS_DIR / "sgcc_scores.parquet", columns=["split", "score"])
        cutoff = float(joblib.load(config.MODELS_DIR / "xgboost_sgcc.joblib")["cutoff"])
    except Exception:
        return None
    test = scores[scores["split"] == "test"]
    suspicious = int((test["score"] >= cutoff).sum())
    return {"customers": len(test), "suspicious": suspicious, "normal": len(test) - suspicious}


def benchmark_trend(max_customers=500):
    """Average weekly usage of the first benchmark customers (read straight from the saved weekly file)."""
    try:
        import joblib
        weekly = np.load(config.MODELS_DIR / "sgcc_weekly.npy", mmap_mode="r")[:max_customers]
        start = joblib.load(config.MODELS_DIR / "sgcc_reference.joblib")["start_date"]
    except Exception:
        return pd.DataFrame(), 0
    weeks = pd.date_range(start, periods=weekly.shape[1], freq="7D")
    return pd.DataFrame({"Week": weeks, "Average daily usage (kWh)": np.asarray(weekly).mean(axis=0)}), len(weekly)


def overview(con, emp, run_id=None, benchmark=None):
    """Counts for the summary cards. Inspection officers only see their own assignments.
    Prediction counts come from one analysis (run_id), from the benchmark counts given, or else from the
    newest result of every customer. Inspection counts always cover every inspection (they are permanent)."""
    officer = emp["role"] == "inspection_officer"
    out = {"officer": officer, "customers": 0, "suspicious": 0, "normal": 0,
           "pending": 0, "assigned": 0, "in_progress": 0, "completed": 0,
           "theft_confirmed": 0, "no_theft_found": 0, "inconclusive": 0, "further_investigation": 0}
    if not officer:
        if benchmark is not None:
            out["customers"], out["suspicious"], out["normal"] = (benchmark["customers"], benchmark["suspicious"],
                                                                  benchmark["normal"])
        else:
            if run_id is None:
                row = con.execute(f"SELECT COUNT(*), COALESCE(SUM(is_suspicious),0) FROM ({LATEST_PREDICTION})").fetchone()
            else:
                row = con.execute("SELECT COUNT(*), COALESCE(SUM(is_suspicious),0) FROM predictions WHERE run_id = ?",
                                  (run_id,)).fetchone()
            out["customers"], out["suspicious"] = row[0], int(row[1])
            out["normal"] = row[0] - int(row[1])
    sql = "SELECT status, outcome, COUNT(*) FROM inspections"
    args = ()
    if officer:
        sql, args = sql + " WHERE assigned_to = ?", (emp["employee_id"],)
    for status, outcome, n in con.execute(sql + " GROUP BY status, outcome", args):
        if status in out:
            out[status] += n
        if status == "completed" and outcome in out:
            out[outcome] += n
    return out


def analysis_runs(con, limit=12):
    rows = con.execute(
        "SELECT r.run_id, r.run_at, r.method, r.n_suspicious, r.n_normal, d.name AS dataset "
        "FROM analysis_runs r JOIN datasets d ON d.dataset_id = r.dataset_id "
        "WHERE r.status = 'completed' AND d.is_archived = 0 ORDER BY r.run_at DESC, r.run_id DESC LIMIT ?", (limit,)).fetchall()
    return pd.DataFrame([dict(r) for r in rows], columns=["run_id", "run_at", "method", "n_suspicious", "n_normal", "dataset"])


def recently_flagged(con, limit=8, run_id=None):
    if run_id is None:
        run = con.execute("SELECT r.run_id, r.run_at FROM analysis_runs r JOIN datasets d ON d.dataset_id = r.dataset_id "
                          "WHERE r.status='completed' AND d.is_archived = 0 ORDER BY r.run_at DESC, r.run_id DESC LIMIT 1").fetchone()
    else:
        run = con.execute("SELECT run_id, run_at FROM analysis_runs WHERE run_id = ? AND status='completed'",
                          (run_id,)).fetchone()
    if not run:
        return pd.DataFrame()
    rows = con.execute(
        "SELECT c.external_id AS customer, p.score, p.rank_in_run FROM predictions p "
        "JOIN customers c ON c.customer_id = p.customer_id "
        "WHERE p.run_id = ? AND p.is_suspicious = 1 ORDER BY p.score DESC LIMIT ?", (run["run_id"], limit)).fetchall()
    df = pd.DataFrame([dict(r) for r in rows])
    if df.empty:
        return df
    df["Analysis date"] = run["run_at"]
    df["score"] = df["score"].map(lambda s: "" if s is None else f"{s:.3f}")
    return df.rename(columns={"customer": "Customer ID", "score": "Suspicion score", "rank_in_run": "Rank"})


def recent_activity(con, emp, limit=10):
    """The latest uploads, analyses and inspection steps, merged into one list (newest first)."""
    items = []
    if emp["role"] != "inspection_officer":
        for r in con.execute("SELECT d.name, d.uploaded_at, e.full_name FROM datasets d JOIN employees e "
                             "ON e.employee_id = d.uploaded_by ORDER BY d.uploaded_at DESC LIMIT 5"):
            items.append((r["uploaded_at"], f"Dataset uploaded: {r['name']} (by {r['full_name']})"))
        for r in con.execute("SELECT r.run_at, r.method, r.n_suspicious, e.full_name FROM analysis_runs r "
                             "JOIN employees e ON e.employee_id = r.run_by WHERE r.status='completed' "
                             "ORDER BY r.run_at DESC LIMIT 5"):
            items.append((r["run_at"], f"Analysis completed: {r['n_suspicious']} suspicious ({r['method']}, by {r['full_name']})"))
    where, args = ("WHERE i.assigned_to = ?", (emp["employee_id"],)) if emp["role"] == "inspection_officer" else ("", ())
    for r in con.execute(f"SELECT i.created_at, i.completed_at, i.status, i.outcome, c.external_id FROM inspections i "
                         f"JOIN customers c ON c.customer_id = i.customer_id {where} ORDER BY i.created_at DESC LIMIT 10", args):
        items.append((r["created_at"], f"Inspection created for customer {r['external_id']}"))
        if r["completed_at"]:
            items.append((r["completed_at"], f"Inspection completed for customer {r['external_id']}: "
                                             f"{(r['outcome'] or '').replace('_', ' ')}"))
    items.sort(key=lambda t: t[0], reverse=True)
    return [{"When": w, "What happened": t} for w, t in items[:limit]]


def weekly_trend(con, max_customers=500, dataset_id=None):
    """Average weekly usage of the customers in one dataset (or the newest visible one with stored usage)."""
    if dataset_id is not None:
        ds = {"dataset_id": dataset_id}
    else:
        ds = con.execute("SELECT s.dataset_id FROM consumption_series s JOIN datasets d ON d.dataset_id = s.dataset_id "
                         "WHERE s.granularity='weekly' AND d.is_archived = 0 ORDER BY s.dataset_id DESC LIMIT 1").fetchone()
    if not ds:
        return pd.DataFrame(), 0
    rows = con.execute("SELECT start_date, values_blob FROM consumption_series WHERE dataset_id=? "
                       "AND granularity='weekly' ORDER BY customer_id LIMIT ?", (ds["dataset_id"], max_customers)).fetchall()
    if not rows:
        return pd.DataFrame(), 0
    start = rows[0]["start_date"]
    series = np.vstack([np.frombuffer(r["values_blob"], dtype="float32") for r in rows])
    weeks = pd.date_range(start, periods=series.shape[1], freq="7D")
    return pd.DataFrame({"Week": weeks, "Average daily usage (kWh)": series.mean(axis=0)}), len(rows)


def notifications(con, employee_id, limit=10):
    rows = con.execute("SELECT notification_id, kind, message, created_at, read_at FROM notifications "
                       "WHERE employee_id = ? ORDER BY notification_id DESC LIMIT ?", (employee_id, limit)).fetchall()
    unread = con.execute("SELECT COUNT(*) FROM notifications WHERE employee_id = ? AND read_at IS NULL",
                         (employee_id,)).fetchone()[0]
    return rows, unread
