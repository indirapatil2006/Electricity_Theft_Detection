"""Customer and inspection rules. Every page calls these functions; none of the rules live in the pages.

Rules kept here (the database enforces the same ones as a second lock):
  * only ONE active inspection (pending / assigned / in progress) per customer; trying to add a second gives a warning
  * only an inspection officer can record an outcome, and only on an inspection assigned to them
  * "theft confirmed" can only come from a completed inspection, never from a model score
  * a completed inspection is final; inspecting again creates a NEW record with a mandatory reason
  * every step is written to the customer timeline and the audit log, which are append-only
  * inspection officers only see customers (and inspections) assigned to them
"""
import sqlite3
from contextlib import contextmanager
from datetime import date

import pandas as pd

from . import permissions
from .stats import LATEST_PREDICTION

ACTIVE = ("pending", "assigned", "in_progress")
OUTCOMES = {
    "theft_confirmed": "Theft confirmed",
    "no_theft_found": "No theft found",
    "inconclusive": "Inconclusive",
    "further_investigation": "Further investigation needed",
}
STATUS_LABELS = {
    "not_inspected": "Not inspected", "pending": "Waiting for an officer", "assigned": "Assigned",
    "in_progress": "In progress", "completed": "Completed", "cancelled": "Cancelled",
    "reinspection_required": "Re-inspection requested",
}
MIN_TEXT = 10          # shortest accepted remark / reason, so "ok" cannot be recorded as evidence


class InspectionError(ValueError):
    """Something the person can fix. The message is written for them."""


class ActiveInspectionExists(InspectionError):
    """The warning shown before a second active inspection. Nothing was changed."""


# ----------------------------------------------------------------- helpers
@contextmanager
def _transaction(con):
    """All-or-nothing: either every row of an action is saved, or none is."""
    if con.in_transaction:
        con.commit()
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
        con.commit()
    except sqlite3.IntegrityError as problem:
        con.rollback()
        if "one_active_inspection" in str(problem) or "UNIQUE" in str(problem):
            raise ActiveInspectionExists("This customer already has an active inspection.") from problem
        raise InspectionError("The database refused this change: " + str(problem)) from problem
    except sqlite3.DatabaseError as problem:
        con.rollback()
        raise InspectionError(str(problem)) from problem
    except Exception:
        con.rollback()
        raise


def _event(con, customer_pk, inspection_id, kind, actor, details=None):
    con.execute("INSERT INTO inspection_events (customer_id, inspection_id, event_type, actor_id, details) "
                "VALUES (?,?,?,?,?)", (customer_pk, inspection_id, kind, actor, details))


def _audit(con, actor, action, inspection_id, details):
    con.execute("INSERT INTO audit_logs (employee_id, action, entity_type, entity_id, details) VALUES (?,?,?,?,?)",
                (actor, action, "inspection", str(inspection_id), details))


def _notify(con, employee_id, kind, message, customer_pk, inspection_id):
    if employee_id:
        con.execute("INSERT INTO notifications (employee_id, kind, message, customer_id, inspection_id) "
                    "VALUES (?,?,?,?,?)", (employee_id, kind, message, customer_pk, inspection_id))


def _text(value, what):
    value = (value or "").strip()
    if len(value) < MIN_TEXT:
        raise InspectionError(f"Write {what} (at least {MIN_TEXT} characters).")
    return value


def _customer(con, customer_pk):
    row = con.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_pk,)).fetchone()
    if not row:
        raise InspectionError("This customer does not exist.")
    return row


def _active(con, customer_pk):
    return con.execute("SELECT i.*, e.full_name AS officer FROM inspections i "
                       "LEFT JOIN employees e ON e.employee_id = i.assigned_to "
                       "WHERE i.customer_id = ? AND i.status IN ('pending','assigned','in_progress')",
                       (customer_pk,)).fetchone()


def _last_completed(con, customer_pk):
    return con.execute("SELECT * FROM inspections WHERE customer_id = ? AND status = 'completed' "
                       "ORDER BY inspection_id DESC LIMIT 1", (customer_pk,)).fetchone()


def _officer(con, officer_id):
    row = con.execute("SELECT e.employee_id, e.full_name FROM employees e JOIN roles r ON r.role_id = e.role_id "
                      "WHERE e.employee_id = ? AND e.is_active = 1 AND r.name = 'inspection_officer'",
                      (officer_id,)).fetchone()
    if not row:
        raise InspectionError("Choose an active inspection officer.")
    return row


def _day(value):
    try:
        day = date.fromisoformat(str(value)[:10])
    except ValueError:
        raise InspectionError("Choose a valid inspection date.") from None
    if day < date.today():
        raise InspectionError("The inspection date cannot be in the past.")
    return day.isoformat()


def _latest_prediction_id(con, customer_pk):
    row = con.execute("SELECT MAX(prediction_id) FROM predictions WHERE customer_id = ?", (customer_pk,)).fetchone()
    return row[0]


def can_see_customer(con, emp, customer_pk):
    if emp["role"] != "inspection_officer":
        return True
    return con.execute("SELECT 1 FROM inspections WHERE customer_id = ? AND assigned_to = ?",
                       (customer_pk, emp["employee_id"])).fetchone() is not None


def _require_access(con, emp, customer_pk):
    if not can_see_customer(con, emp, customer_pk):
        raise PermissionError("This customer is not assigned to you.")


# ----------------------------------------------------------------- reading
def officers(con):
    """Active inspection officers with their current number of open inspections."""
    rows = con.execute(
        "SELECT e.employee_id, e.full_name, "
        "(SELECT COUNT(*) FROM inspections i WHERE i.assigned_to = e.employee_id "
        " AND i.status IN ('assigned','in_progress')) AS open_jobs "
        "FROM employees e JOIN roles r ON r.role_id = e.role_id "
        "WHERE e.is_active = 1 AND r.name = 'inspection_officer' ORDER BY e.full_name").fetchall()
    return [dict(r) for r in rows]


def list_customers(con, emp, search="", status="All", suspicious_only=False, limit=5000):
    """One row per customer, using the newest prediction. No benchmark labels are ever included."""
    sql = f"""
        SELECT c.customer_id AS customer_pk, c.external_id AS "Customer ID", c.source_system AS "Source",
               p.score AS score, p.is_suspicious AS flagged, s.status AS status,
               (SELECT i.outcome FROM inspections i WHERE i.customer_id = c.customer_id AND i.status = 'completed'
                ORDER BY i.inspection_id DESC LIMIT 1) AS outcome,
               (SELECT e.full_name FROM inspections i JOIN employees e ON e.employee_id = i.assigned_to
                WHERE i.customer_id = c.customer_id AND i.status IN ('assigned','in_progress') LIMIT 1) AS officer
        FROM customers c
        JOIN customer_inspection_status s ON s.customer_id = c.customer_id
        LEFT JOIN ({LATEST_PREDICTION}) p ON p.customer_id = c.customer_id
        WHERE (p.customer_id IS NOT NULL
               OR EXISTS (SELECT 1 FROM inspections x WHERE x.customer_id = c.customer_id))"""
    # (customers whose only dataset was removed and who were never inspected are hidden; inspected ones always stay)
    args = []
    if emp["role"] == "inspection_officer":
        sql += " AND EXISTS (SELECT 1 FROM inspections i WHERE i.customer_id = c.customer_id AND i.assigned_to = ?)"
        args.append(emp["employee_id"])
    if search.strip():
        sql += " AND c.external_id LIKE ?"
        args.append(f"{search.strip()}%")
    if status != "All":
        sql += " AND s.status = ?"
        args.append(status)
    if suspicious_only:
        sql += " AND p.is_suspicious = 1"
    sql += " ORDER BY (p.score IS NULL), p.score DESC, c.customer_id LIMIT ?"
    args.append(int(limit))
    return pd.DataFrame([dict(r) for r in con.execute(sql, args).fetchall()])


def customer_profile(con, emp, customer_pk):
    _require_access(con, emp, customer_pk)
    cust = dict(_customer(con, customer_pk))
    pred = con.execute(
        "SELECT p.*, r.run_at, d.name AS dataset FROM predictions p JOIN analysis_runs r ON r.run_id = p.run_id "
        "JOIN datasets d ON d.dataset_id = r.dataset_id WHERE p.customer_id = ? AND d.is_archived = 0 "
        "ORDER BY p.prediction_id DESC LIMIT 1",
        (customer_pk,)).fetchone()
    status = con.execute("SELECT status FROM customer_inspection_status WHERE customer_id = ?", (customer_pk,)).fetchone()[0]
    active = _active(con, customer_pk)
    last = _last_completed(con, customer_pk)
    open_request = con.execute("SELECT r.*, e.full_name AS requester FROM reinspection_requests r "
                               "JOIN employees e ON e.employee_id = r.requested_by "
                               "WHERE r.customer_id = ? AND r.status = 'requested'", (customer_pk,)).fetchone()
    return {"customer": cust, "prediction": dict(pred) if pred else None, "status": status,
            "active": dict(active) if active else None, "last_completed": dict(last) if last else None,
            "open_request": dict(open_request) if open_request else None}


def previous_inspections(con, emp, customer_pk=None, external_id=None, source="SGCC"):
    """Finished inspections of a customer, newest first (for the 'previously inspected' banner).
    Works from the permanent inspection records, so it still answers after a dataset was removed."""
    if customer_pk is None:
        row = con.execute("SELECT customer_id FROM customers WHERE source_system = ? AND external_id = ?",
                          (source, str(external_id))).fetchone()
        if not row:
            return []
        customer_pk = row[0]
    if not can_see_customer(con, emp, customer_pk):
        return []
    rows = con.execute(
        "SELECT i.inspection_id, i.outcome, i.completed_at, i.remarks, i.reinspection_of, e.full_name AS officer "
        "FROM inspections i LEFT JOIN employees e ON e.employee_id = i.assigned_to "
        "WHERE i.customer_id = ? AND i.status = 'completed' ORDER BY i.inspection_id DESC", (customer_pk,)).fetchall()
    return [dict(r) for r in rows]


def timeline(con, emp, customer_pk):
    _require_access(con, emp, customer_pk)
    rows = con.execute("SELECT ev.at, ev.event_type, ev.details, ev.inspection_id, e.full_name AS actor "
                       "FROM inspection_events ev LEFT JOIN employees e ON e.employee_id = ev.actor_id "
                       "WHERE ev.customer_id = ? ORDER BY ev.event_id DESC", (customer_pk,)).fetchall()
    return [dict(r) for r in rows]


def list_inspections(con, emp, status="All", search=""):
    sql = ("SELECT i.inspection_id, i.customer_id AS customer_pk, c.external_id AS customer, i.status, i.outcome, "
           "i.scheduled_date, i.created_at, i.completed_at, i.remarks, i.reinspection_of, i.reinspection_reason, "
           "o.full_name AS officer, a.full_name AS assigned_by_name FROM inspections i "
           "JOIN customers c ON c.customer_id = i.customer_id "
           "LEFT JOIN employees o ON o.employee_id = i.assigned_to "
           "LEFT JOIN employees a ON a.employee_id = i.assigned_by WHERE 1 = 1")
    args = []
    if emp["role"] == "inspection_officer":
        sql += " AND i.assigned_to = ?"
        args.append(emp["employee_id"])
    if status == "active":
        sql += " AND i.status IN ('pending','assigned','in_progress')"
    elif status != "All":
        sql += " AND i.status = ?"
        args.append(status)
    if search.strip():
        sql += " AND c.external_id LIKE ?"
        args.append(f"{search.strip()}%")
    sql += " ORDER BY i.inspection_id DESC LIMIT 2000"
    return pd.DataFrame([dict(r) for r in con.execute(sql, args).fetchall()])


def list_requests(con, status="requested"):
    rows = con.execute("SELECT r.request_id, r.customer_id AS customer_pk, c.external_id AS customer, r.reason, "
                       "r.status, r.requested_at, e.full_name AS requester FROM reinspection_requests r "
                       "JOIN customers c ON c.customer_id = r.customer_id "
                       "JOIN employees e ON e.employee_id = r.requested_by WHERE r.status = ? "
                       "ORDER BY r.request_id", (status,)).fetchall()
    return pd.DataFrame([dict(r) for r in rows])


# ----------------------------------------------------------------- assigning
def assign(con, emp, customer_pk, officer_id, scheduled_date):
    """Give a customer to an officer. Warns (and changes nothing) if an inspection is already active."""
    permissions.require(emp["role"], "assign_inspection")
    _customer(con, customer_pk)
    officer, day = _officer(con, officer_id), _day(scheduled_date)
    with _transaction(con):
        active = _active(con, customer_pk)
        if active and not (active["status"] == "pending" and active["assigned_to"] is None):
            who = f" with {active['officer']}" if active["officer"] else ""
            raise ActiveInspectionExists(
                f"Warning: this customer already has an active inspection (#{active['inspection_id']}, "
                f"{STATUS_LABELS[active['status']].lower()}{who}). Finish or cancel it before starting another.")
        if active:      # a re-inspection waiting for an officer
            con.execute("UPDATE inspections SET assigned_to=?, assigned_by=?, status='assigned', scheduled_date=? "
                        "WHERE inspection_id=?", (officer["employee_id"], emp["employee_id"], day, active["inspection_id"]))
            inspection_id = active["inspection_id"]
        else:
            if _last_completed(con, customer_pk):
                raise InspectionError("This customer was inspected before. Use re-inspection, which needs a reason.")
            inspection_id = con.execute(
                "INSERT INTO inspections (customer_id, prediction_id, assigned_to, assigned_by, status, scheduled_date) "
                "VALUES (?,?,?,?, 'assigned', ?)",
                (customer_pk, _latest_prediction_id(con, customer_pk), officer["employee_id"],
                 emp["employee_id"], day)).lastrowid
        _event(con, customer_pk, inspection_id, "assigned", emp["employee_id"],
               f"Assigned to {officer['full_name']} for {day}")
        _notify(con, officer["employee_id"], "inspection",
                f"New inspection assigned: customer {_customer(con, customer_pk)['external_id']} on {day}",
                customer_pk, inspection_id)
        _audit(con, emp["employee_id"], "inspection_assigned", inspection_id, f"to {officer['full_name']}, {day}")
    return inspection_id


def reassign(con, emp, inspection_id, officer_id, scheduled_date):
    """Move an inspection that has not started to another officer."""
    permissions.require(emp["role"], "assign_inspection")
    officer, day = _officer(con, officer_id), _day(scheduled_date)
    with _transaction(con):
        row = con.execute("SELECT * FROM inspections WHERE inspection_id = ?", (inspection_id,)).fetchone()
        if not row or row["status"] != "assigned":
            raise InspectionError("Only an assigned inspection that has not started can be moved to another officer.")
        con.execute("UPDATE inspections SET assigned_to=?, assigned_by=?, scheduled_date=? WHERE inspection_id=?",
                    (officer["employee_id"], emp["employee_id"], day, inspection_id))
        _event(con, row["customer_id"], inspection_id, "reassigned", emp["employee_id"],
               f"Moved to {officer['full_name']} for {day}")
        _notify(con, officer["employee_id"], "inspection", "An inspection was assigned to you.",
                row["customer_id"], inspection_id)
        _audit(con, emp["employee_id"], "inspection_reassigned", inspection_id, f"to {officer['full_name']}")


def cancel(con, emp, inspection_id, reason):
    permissions.require(emp["role"], "assign_inspection")
    reason = _text(reason, "the reason for cancelling")
    with _transaction(con):
        row = con.execute("SELECT * FROM inspections WHERE inspection_id = ?", (inspection_id,)).fetchone()
        if not row or row["status"] not in ACTIVE:
            raise InspectionError("Only an active inspection can be cancelled.")
        con.execute("UPDATE inspections SET status='cancelled', remarks=? WHERE inspection_id=?", (reason, inspection_id))
        _event(con, row["customer_id"], inspection_id, "cancelled", emp["employee_id"], reason)
        _notify(con, row["assigned_to"], "inspection", "An inspection assigned to you was cancelled.",
                row["customer_id"], inspection_id)
        _audit(con, emp["employee_id"], "inspection_cancelled", inspection_id, reason[:200])


# ----------------------------------------------------------------- the officer's work
def start(con, emp, inspection_id):
    permissions.require(emp["role"], "submit_inspection_outcome")
    with _transaction(con):
        row = con.execute("SELECT * FROM inspections WHERE inspection_id = ?", (inspection_id,)).fetchone()
        if not row or row["assigned_to"] != emp["employee_id"]:
            raise PermissionError("This inspection is not assigned to you.")
        if row["status"] != "assigned":
            raise InspectionError("Only an assigned inspection can be started.")
        con.execute("UPDATE inspections SET status='in_progress', started_at=datetime('now') WHERE inspection_id=?",
                    (inspection_id,))
        _event(con, row["customer_id"], inspection_id, "started", emp["employee_id"])
        _audit(con, emp["employee_id"], "inspection_started", inspection_id, "")


def submit_outcome(con, emp, inspection_id, outcome, remarks):
    """Record what the officer found. Final: it cannot be edited afterwards."""
    permissions.require(emp["role"], "submit_inspection_outcome")
    if outcome not in OUTCOMES:
        raise InspectionError("Choose an outcome.")
    remarks = _text(remarks, "what you found (remarks)")
    with _transaction(con):
        row = con.execute("SELECT * FROM inspections WHERE inspection_id = ?", (inspection_id,)).fetchone()
        if not row or row["assigned_to"] != emp["employee_id"]:
            raise PermissionError("This inspection is not assigned to you.")
        if row["status"] not in ("assigned", "in_progress"):
            raise InspectionError("This inspection is already closed and cannot be changed.")
        con.execute("UPDATE inspections SET status='completed', outcome=?, remarks=?, completed_at=datetime('now'), "
                    "started_at=COALESCE(started_at, datetime('now')) WHERE inspection_id=?",
                    (outcome, remarks, inspection_id))
        customer = _customer(con, row["customer_id"])
        _event(con, row["customer_id"], inspection_id, "completed", emp["employee_id"],
               f"{OUTCOMES[outcome]}. {remarks}")
        if outcome == "further_investigation":
            con.execute("INSERT INTO reinspection_requests (customer_id, requested_by, reason) VALUES (?,?,?)",
                        (row["customer_id"], emp["employee_id"], remarks))
            _event(con, row["customer_id"], inspection_id, "reinspection_requested", emp["employee_id"],
                   "Automatically requested: further investigation needed")
        _notify(con, row["assigned_by"], "inspection",
                f"Inspection finished for customer {customer['external_id']}: {OUTCOMES[outcome]}",
                row["customer_id"], inspection_id)
        _audit(con, emp["employee_id"], "inspection_completed", inspection_id, outcome)


# ----------------------------------------------------------------- re-inspection
def request_reinspection(con, emp, customer_pk, reason):
    permissions.require(emp["role"], "request_reinspection")
    reason = _text(reason, "why this customer needs another inspection")
    _require_access(con, emp, customer_pk)
    with _transaction(con):
        _customer(con, customer_pk)
        if _active(con, customer_pk):
            raise ActiveInspectionExists("This customer already has an active inspection, so another is not needed yet.")
        if not _last_completed(con, customer_pk):
            raise InspectionError("A re-inspection needs an earlier completed inspection.")
        if con.execute("SELECT 1 FROM reinspection_requests WHERE customer_id=? AND status='requested'",
                       (customer_pk,)).fetchone():
            raise InspectionError("A re-inspection has already been requested for this customer.")
        rid = con.execute("INSERT INTO reinspection_requests (customer_id, requested_by, reason) VALUES (?,?,?)",
                          (customer_pk, emp["employee_id"], reason)).lastrowid
        _event(con, customer_pk, None, "reinspection_requested", emp["employee_id"], reason)
        for sup in con.execute("SELECT e.employee_id FROM employees e JOIN roles r ON r.role_id = e.role_id "
                               "WHERE e.is_active = 1 AND r.name IN ('supervisor','administrator') "
                               "AND e.employee_id <> ?", (emp["employee_id"],)).fetchall():
            _notify(con, sup[0], "reinspection", "A re-inspection was requested and needs a decision.",
                    customer_pk, None)
        _audit(con, emp["employee_id"], "reinspection_requested", rid, reason[:200])
    return rid


def decide_reinspection(con, emp, request_id, approve):
    """Approving creates a NEW inspection record that waits for an officer. The old one is never touched."""
    permissions.require(emp["role"], "approve_reinspection")
    with _transaction(con):
        req = con.execute("SELECT * FROM reinspection_requests WHERE request_id = ?", (request_id,)).fetchone()
        if not req or req["status"] != "requested":
            raise InspectionError("This request has already been decided.")
        con.execute("UPDATE reinspection_requests SET status=?, decided_by=?, decided_at=datetime('now') "
                    "WHERE request_id=?", ("approved" if approve else "rejected", emp["employee_id"], request_id))
        new_id = None
        if approve:
            if _active(con, req["customer_id"]):
                raise ActiveInspectionExists("This customer already has an active inspection.")
            last = _last_completed(con, req["customer_id"])
            new_id = con.execute(
                "INSERT INTO inspections (customer_id, prediction_id, status, reinspection_of, reinspection_reason) "
                "VALUES (?,?, 'pending', ?, ?)",
                (req["customer_id"], _latest_prediction_id(con, req["customer_id"]), last["inspection_id"],
                 req["reason"])).lastrowid
        _event(con, req["customer_id"], new_id, "reinspection_approved" if approve else "reinspection_rejected",
               emp["employee_id"], req["reason"])
        _notify(con, req["requested_by"], "reinspection",
                "Your re-inspection request was " + ("approved." if approve else "rejected."),
                req["customer_id"], new_id)
        _audit(con, emp["employee_id"], "reinspection_approved" if approve else "reinspection_rejected",
               request_id, "")
    return new_id


def start_reinspection(con, emp, customer_pk, reason, officer_id, scheduled_date):
    """Supervisor/administrator shortcut: re-inspect straight away, with a mandatory reason."""
    permissions.require(emp["role"], "approve_reinspection")
    reason = _text(reason, "the reason for the re-inspection")
    officer, day = _officer(con, officer_id), _day(scheduled_date)
    with _transaction(con):
        _customer(con, customer_pk)
        if _active(con, customer_pk):
            raise ActiveInspectionExists("This customer already has an active inspection. Finish or cancel it first.")
        last = _last_completed(con, customer_pk)
        if not last:
            raise InspectionError("A re-inspection needs an earlier completed inspection.")
        new_id = con.execute(
            "INSERT INTO inspections (customer_id, prediction_id, assigned_to, assigned_by, status, scheduled_date, "
            "reinspection_of, reinspection_reason) VALUES (?,?,?,?, 'assigned', ?, ?, ?)",
            (customer_pk, _latest_prediction_id(con, customer_pk), officer["employee_id"], emp["employee_id"],
             day, last["inspection_id"], reason)).lastrowid
        # an open request for this customer is answered by this re-inspection
        con.execute("UPDATE reinspection_requests SET status='approved', decided_by=?, decided_at=datetime('now') "
                    "WHERE customer_id=? AND status='requested'", (emp["employee_id"], customer_pk))
        _event(con, customer_pk, new_id, "reinspection_assigned", emp["employee_id"],
               f"To {officer['full_name']} for {day}. Reason: {reason}")
        _notify(con, officer["employee_id"], "inspection",
                f"Re-inspection assigned: customer {_customer(con, customer_pk)['external_id']} on {day}",
                customer_pk, new_id)
        _audit(con, emp["employee_id"], "reinspection_assigned", new_id, reason[:200])
    return new_id
