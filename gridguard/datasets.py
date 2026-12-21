"""Save and read dataset analyses. Everything is stored in the database, so it survives a restart.

Rules kept here:
  * a customer is identified by (source_system, external_id), so the SAME customer uploaded again
    maps to the SAME customer record (and later to the same inspection history)
  * saving is all-or-nothing: if anything fails, nothing is stored
  * the benchmark labels (SGCC FLAG) are only readable by roles allowed to see them
"""
import hashlib
import json

import numpy as np
import pandas as pd

from . import audit, permissions
from .ml.features import sf
from .inspections import InspectionError
from .ml.predictor import evaluate


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_same_file(con, sha):
    return con.execute(
        "SELECT d.dataset_id, d.name, d.uploaded_at, e.full_name FROM datasets d "
        "JOIN employees e ON e.employee_id = d.uploaded_by WHERE d.file_sha256 = ? AND d.is_archived = 0 "
        "ORDER BY d.dataset_id DESC LIMIT 1", (sha,)).fetchone()


def save_analysis(con, emp, *, name, file_name, file_sha256, analysis, predictor, source_system="SGCC"):
    """Store the dataset, its customers, scores, labels and weekly usage. Returns the new run_id."""
    permissions.require(emp["role"], "upload_dataset")
    permissions.require(emp["role"], "run_analysis")
    if analysis.table is None:
        raise ValueError("There is no analysis to save.")
    table, cleaned = analysis.table, analysis.cleaned
    n = len(table)
    n_susp = int(table["is_suspicious"].sum())
    weekly = sf.weekly_means(cleaned.v).astype("float32")
    row_of = {cid: i for i, cid in enumerate(cleaned.ids)}
    susp = table[table["is_suspicious"]]
    explanations = dict(zip(susp["customer_id"], (json.dumps(e) for e in predictor.explain_many(
        analysis.features.loc[susp["customer_id"]], top=6)))) if len(susp) else {}
    try:
        con.execute("BEGIN")
        ds = con.execute(
            "INSERT INTO datasets (name, file_name, file_sha256, kind, source_system, n_customers, n_days, "
            "start_date, has_labels, uploaded_by) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (name, file_name, file_sha256, "sgcc_matrix", source_system, n, int(cleaned.v.shape[1]),
             str(cleaned.dates[0].date()), int(cleaned.y is not None), emp["employee_id"])).lastrowid
        con.executemany("INSERT OR IGNORE INTO customers (source_system, external_id) VALUES (?,?)",
                        [(source_system, c) for c in table["customer_id"]])
        pk = dict(con.execute("SELECT external_id, customer_id FROM customers WHERE source_system = ?",
                              (source_system,)).fetchall())
        run = con.execute(
            "INSERT INTO analysis_runs (dataset_id, method, model_version, cutoff, run_by, status) "
            "VALUES (?,?,?,?,?, 'running')",
            (ds, "xgboost_sgcc", f"xgboost_sgcc cutoff {predictor.cutoff:.3f}", predictor.cutoff,
             emp["employee_id"])).lastrowid
        con.executemany(
            "INSERT INTO predictions (run_id, customer_id, score, is_suspicious, rank_in_run, explanation) "
            "VALUES (?,?,?,?,?,?)",
            [(run, pk[r.customer_id], float(r.score), int(r.is_suspicious), int(r.rank),
              explanations.get(r.customer_id)) for r in table.itertuples()])
        con.executemany(
            "INSERT INTO consumption_series (dataset_id, customer_id, granularity, start_date, values_blob) "
            "VALUES (?,?,'weekly',?,?)",
            [(ds, pk[cid], str(cleaned.dates[0].date()), weekly[row_of[cid]].tobytes()) for cid in table["customer_id"]])
        if cleaned.y is not None:
            con.executemany("INSERT INTO benchmark_labels (dataset_id, customer_id, flag) VALUES (?,?,?)",
                            [(ds, pk[cid], int(cleaned.y[row_of[cid]])) for cid in table["customer_id"]])
        con.execute("UPDATE analysis_runs SET status='completed', n_suspicious=?, n_normal=? WHERE run_id=?",
                    (n_susp, n - n_susp, run))
        # tell supervisors and administrators (not the person who ran it)
        message = f"New analysis completed: {n_susp:,} suspicious of {n:,} customers ({name})"
        con.executemany(
            "INSERT INTO notifications (employee_id, kind, message, run_id) VALUES (?,?,?,?)",
            [(r[0], "analysis", message, run) for r in con.execute(
                "SELECT e.employee_id FROM employees e JOIN roles r ON r.role_id = e.role_id "
                "WHERE e.is_active = 1 AND r.name IN ('administrator','supervisor') AND e.employee_id <> ?",
                (emp["employee_id"],)).fetchall()])
        for action, entity, eid, details in (
                ("dataset_uploaded", "dataset", ds, f"{file_name} ({n:,} customers)"),
                ("analysis_run", "analysis_run", run, f"{n_susp:,} suspicious, {n - n_susp:,} normal")):
            con.execute("INSERT INTO audit_logs (employee_id, action, entity_type, entity_id, details) "
                        "VALUES (?,?,?,?,?)", (emp["employee_id"], action, entity, str(eid), details))
        con.commit()
    except Exception as problem:
        con.rollback()
        audit.log(con, emp["employee_id"], "analysis_failed", "dataset", None, f"{file_name}: {problem}"[:300])
        raise
    return run


# ----------------------------------------------------------------- reading
def list_runs(con, search="", since=None, until=None):
    sql = ("SELECT r.run_id, r.run_at, d.dataset_id, d.name AS dataset, d.file_name, r.method, e.full_name AS run_by, "
           "d.n_customers, r.n_suspicious, r.n_normal, d.has_labels FROM analysis_runs r "
           "JOIN datasets d ON d.dataset_id = r.dataset_id JOIN employees e ON e.employee_id = r.run_by "
           "WHERE r.status = 'completed' AND d.is_archived = 0")
    args = []
    if search.strip():
        sql += " AND (d.name LIKE ? OR d.file_name LIKE ?)"
        args += [f"%{search.strip()}%"] * 2
    if since:
        sql += " AND date(r.run_at) >= ?"
        args.append(str(since))
    if until:
        sql += " AND date(r.run_at) <= ?"
        args.append(str(until))
    rows = con.execute(sql + " ORDER BY r.run_id DESC", args).fetchall()
    return pd.DataFrame([dict(r) for r in rows])


def run_info(con, run_id):
    row = con.execute(
        "SELECT r.*, d.name AS dataset, d.file_name, d.n_customers, d.n_days, d.start_date, d.has_labels, "
        "d.source_system, e.full_name AS run_by FROM analysis_runs r JOIN datasets d ON d.dataset_id = r.dataset_id "
        "JOIN employees e ON e.employee_id = r.run_by WHERE r.run_id = ?", (run_id,)).fetchone()
    return dict(row) if row else None


def run_results(con, run_id):
    rows = con.execute(
        "SELECT p.rank_in_run AS rank, c.external_id AS customer_id, p.score, p.is_suspicious, p.customer_id AS customer_pk "
        "FROM predictions p JOIN customers c ON c.customer_id = p.customer_id WHERE p.run_id = ? "
        "ORDER BY p.rank_in_run", (run_id,)).fetchall()
    df = pd.DataFrame([dict(r) for r in rows])
    if not df.empty:
        df["is_suspicious"] = df["is_suspicious"].astype(bool)
    return df


def explanation_for(con, run_id, customer_pk):
    row = con.execute("SELECT explanation FROM predictions WHERE run_id = ? AND customer_id = ?",
                      (run_id, customer_pk)).fetchone()
    return json.loads(row[0]) if row and row[0] else None


def series_for(con, run_id, customer_pk):
    row = con.execute(
        "SELECT s.start_date, s.values_blob FROM consumption_series s JOIN analysis_runs r ON r.dataset_id = s.dataset_id "
        "WHERE r.run_id = ? AND s.customer_id = ? AND s.granularity = 'weekly'", (run_id, customer_pk)).fetchone()
    if not row:
        return None
    values = np.frombuffer(row["values_blob"], dtype="float32")
    return pd.DataFrame({"Week": pd.date_range(row["start_date"], periods=len(values), freq="7D"),
                         "Average daily usage (kWh)": values})


def run_metrics(con, emp, run_id, reference):
    """Benchmark metrics for a labelled run. Only administrators and analysts may read the labels."""
    permissions.require(emp["role"], "view_benchmark_labels")
    info = run_info(con, run_id)
    if not info or not info["has_labels"]:
        return None
    rows = con.execute(
        "SELECT c.external_id, p.score, l.flag FROM predictions p JOIN customers c ON c.customer_id = p.customer_id "
        "JOIN benchmark_labels l ON l.customer_id = p.customer_id AND l.dataset_id = ? WHERE p.run_id = ?",
        (info["dataset_id"], run_id)).fetchall()
    df = pd.DataFrame([dict(r) for r in rows], columns=["external_id", "score", "flag"])
    seen = df["external_id"].isin(set(reference["train_ids"])).to_numpy()
    out = {"all": evaluate(df["flag"].to_numpy(), df["score"].to_numpy(), info["cutoff"]),
           "n_seen": int(seen.sum()), "unseen": None}
    y_u = df["flag"].to_numpy()[~seen]
    if (~seen).sum() and 0 < y_u.sum() < len(y_u):
        out["unseen"] = evaluate(y_u, df["score"].to_numpy()[~seen], info["cutoff"])
    return out


# ----------------------------------------------------------------- choosing and removing datasets
def active_datasets(con):
    """Datasets that have not been removed, newest first, each with its latest finished analysis."""
    rows = con.execute(
        "SELECT d.dataset_id, d.name, d.n_customers, d.has_labels, r.run_id, r.run_at, r.cutoff FROM datasets d "
        "JOIN analysis_runs r ON r.run_id = (SELECT MAX(run_id) FROM analysis_runs "
        "WHERE dataset_id = d.dataset_id AND status = 'completed') "
        "WHERE d.is_archived = 0 ORDER BY r.run_id DESC").fetchall()
    return [dict(r) for r in rows]


def inspection_count(con, dataset_id):
    """How many inspection records are linked to this dataset's predictions."""
    return con.execute(
        "SELECT COUNT(DISTINCT i.inspection_id) FROM inspections i "
        "JOIN predictions p ON p.prediction_id = i.prediction_id "
        "JOIN analysis_runs r ON r.run_id = p.run_id WHERE r.dataset_id = ?", (dataset_id,)).fetchone()[0]


def archive_dataset(con, emp, dataset_id):
    """Remove a dataset from every list and chart. Nothing is deleted: its predictions stay because inspection
    records point at them, and inspection history, the timeline and the audit log are never touched."""
    permissions.require(emp["role"], "remove_dataset")
    row = con.execute("SELECT name, is_archived FROM datasets WHERE dataset_id = ?", (dataset_id,)).fetchone()
    if not row:
        raise InspectionError("This dataset does not exist.")
    if row["is_archived"]:
        raise InspectionError("This dataset was already removed.")
    kept = inspection_count(con, dataset_id)
    con.execute("UPDATE datasets SET is_archived = 1, archived_at = datetime('now'), archived_by = ? WHERE dataset_id = ?",
                (emp["employee_id"], dataset_id))
    con.commit()
    audit.log(con, emp["employee_id"], "dataset_removed", "dataset", dataset_id,
              f"{row['name']}; {kept} inspection record(s) kept")
    return kept


def screening_table(con, run_id, dataset_id, reference, with_labels):
    """One saved analysis as a table for the Screening page. Benchmark labels are read only when asked for."""
    flag = "l.flag" if with_labels else "NULL"
    rows = con.execute(
        f"SELECT c.customer_id AS customer_pk, c.external_id AS customer_id, p.score, p.is_suspicious, "
        f"{flag} AS true_flag FROM predictions p JOIN customers c ON c.customer_id = p.customer_id "
        f"LEFT JOIN benchmark_labels l ON l.customer_id = p.customer_id AND l.dataset_id = ? "
        f"WHERE p.run_id = ?", (dataset_id, run_id)).fetchall()
    df = pd.DataFrame([dict(r) for r in rows], columns=["customer_pk", "customer_id", "score", "is_suspicious", "true_flag"])
    train = set(reference["train_ids"])
    df["split"] = np.where(df["customer_id"].isin(train), "train", "test")
    if not with_labels:
        df = df.drop(columns=["true_flag"])
    return df.set_index("customer_pk")
