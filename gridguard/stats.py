"""Every number on the dashboard is calculated here from the database. Nothing is typed in by hand."""
import numpy as np
import pandas as pd

LATEST_PREDICTION = """
    WITH latest AS (SELECT customer_id, MAX(prediction_id) AS pid FROM predictions GROUP BY customer_id)
    SELECT p.* FROM latest l JOIN predictions p ON p.prediction_id = l.pid
"""


def overview(con, emp):
    """Counts for the summary cards. Inspection officers only see their own assignments."""
    officer = emp["role"] == "inspection_officer"
    out = {"officer": officer, "customers": 0, "suspicious": 0, "normal": 0,
           "pending": 0, "assigned": 0, "in_progress": 0, "completed": 0,
           "theft_confirmed": 0, "no_theft_found": 0, "inconclusive": 0, "further_investigation": 0}
    if not officer:
        row = con.execute(f"SELECT COUNT(*), COALESCE(SUM(is_suspicious),0) FROM ({LATEST_PREDICTION})").fetchone()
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
        "WHERE r.status = 'completed' ORDER BY r.run_at DESC, r.run_id DESC LIMIT ?", (limit,)).fetchall()
    return pd.DataFrame([dict(r) for r in rows], columns=["run_id", "run_at", "method", "n_suspicious", "n_normal", "dataset"])


def recently_flagged(con, limit=8):
    run = con.execute("SELECT run_id, run_at FROM analysis_runs WHERE status='completed' "
                      "ORDER BY run_at DESC, run_id DESC LIMIT 1").fetchone()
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


def weekly_trend(con, max_customers=500):
    """Average weekly usage of the customers in the latest dataset that has stored weekly series."""
    ds = con.execute("SELECT dataset_id FROM consumption_series WHERE granularity='weekly' "
                     "ORDER BY dataset_id DESC LIMIT 1").fetchone()
    if not ds:
        return pd.DataFrame(), 0
    rows = con.execute("SELECT start_date, values_blob FROM consumption_series WHERE dataset_id=? "
                       "AND granularity='weekly' ORDER BY customer_id LIMIT ?", (ds["dataset_id"], max_customers)).fetchall()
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
