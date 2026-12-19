"""Sign-in check with a short lock-out after repeated wrong passwords."""
import time

from . import audit, config
from .security import DUMMY_HASH, verify_password

_failures = {}   # e-mail -> times of recent wrong attempts (kept in memory while the app runs)

GENERIC_ERROR = "Incorrect e-mail or password."


def _recent(email, now):
    times = [t for t in _failures.get(email, []) if now - t < config.LOCKOUT_SECONDS]
    _failures[email] = times
    return times


def authenticate(con, email, password):
    """Return (employee_dict, "") if the sign-in is right, otherwise (None, message).
    The message never reveals whether the e-mail exists."""
    email = (email or "").strip().lower()
    now = time.time()
    if len(_recent(email, now)) >= config.MAX_FAILED_LOGINS:
        audit.log(con, None, "login_blocked", details=email)
        return None, "Too many wrong attempts. Please wait a few minutes and try again."

    row = con.execute(
        "SELECT e.employee_id, e.email, e.full_name, e.password_hash, e.is_active, e.theme, "
        "e.must_change_password, e.is_demo_account, r.name AS role "
        "FROM employees e JOIN roles r ON r.role_id = e.role_id WHERE e.email = ?", (email,)).fetchone()
    # Always run one hash check, even for unknown e-mails, so timing gives nothing away.
    password_ok = verify_password(password or "", row["password_hash"] if row else DUMMY_HASH)

    if not (row and password_ok and row["is_active"]):
        _failures.setdefault(email, []).append(now)
        audit.log(con, row["employee_id"] if row else None, "login_failed", details=email)
        return None, GENERIC_ERROR

    _failures.pop(email, None)
    con.execute("UPDATE employees SET last_login_at = datetime('now') WHERE employee_id = ?",
                (row["employee_id"],))
    con.commit()
    audit.log(con, row["employee_id"], "login", "employee", row["employee_id"])
    return {k: row[k] for k in ("employee_id", "email", "full_name", "role", "theme",
                                "must_change_password", "is_demo_account")}, ""
