"""Create employees, reset and change passwords."""
import re

from . import audit, config
from .security import hash_password, password_problems, verify_password

_EMAIL = re.compile(r"^[^@\s]+@([^@\s]+\.[^@\s]+)$")


def _role_id(con, role):
    row = con.execute("SELECT role_id FROM roles WHERE name = ?", (role,)).fetchone()
    if not row:
        raise ValueError(f"Unknown role: {role}")
    return row["role_id"]


def create_employee(con, *, email, full_name, role, password, created_by=None,
                    is_demo=False, must_change=True):
    """Add an employee. Raises ValueError with a plain message if anything is wrong."""
    email = (email or "").strip().lower()
    match = _EMAIL.match(email)
    if not match:
        raise ValueError("Enter a valid e-mail address.")
    if match.group(1) not in config.APPROVED_EMAIL_DOMAINS:
        raise ValueError("This e-mail domain is not approved. Approved: "
                         + ", ".join("@" + d for d in config.APPROVED_EMAIL_DOMAINS))
    if not (full_name or "").strip():
        raise ValueError("Enter the employee's full name.")
    problems = password_problems(password or "", email)
    if problems:
        raise ValueError(" ".join(problems))
    if con.execute("SELECT 1 FROM employees WHERE email = ?", (email,)).fetchone():
        raise ValueError("An employee with this e-mail already exists.")
    cur = con.execute(
        "INSERT INTO employees (email, full_name, password_hash, role_id, must_change_password, "
        "is_demo_account, created_by) VALUES (?,?,?,?,?,?,?)",
        (email, full_name.strip(), hash_password(password), _role_id(con, role),
         int(must_change), int(is_demo), created_by))
    con.commit()
    audit.log(con, created_by, "account_created", "employee", cur.lastrowid, f"{email} as {role}")
    return cur.lastrowid


def reset_password(con, email, new_password, by=None, must_change=True):
    """Administrator action: set a new password for an employee."""
    email = email.strip().lower()
    row = con.execute("SELECT employee_id FROM employees WHERE email = ?", (email,)).fetchone()
    if not row:
        raise ValueError("No employee with this e-mail.")
    problems = password_problems(new_password, email)
    if problems:
        raise ValueError(" ".join(problems))
    con.execute("UPDATE employees SET password_hash = ?, must_change_password = ? WHERE employee_id = ?",
                (hash_password(new_password), int(must_change), row["employee_id"]))
    con.commit()
    audit.log(con, by, "password_reset", "employee", row["employee_id"], email)


def change_password(con, employee_id, old_password, new_password):
    """An employee changes their own password."""
    row = con.execute("SELECT email, password_hash FROM employees WHERE employee_id = ?",
                      (employee_id,)).fetchone()
    if not row or not verify_password(old_password or "", row["password_hash"]):
        raise ValueError("The current password is not correct.")
    problems = password_problems(new_password, row["email"])
    if problems:
        raise ValueError(" ".join(problems))
    if verify_password(new_password, row["password_hash"]):
        raise ValueError("Choose a password that is different from the current one.")
    con.execute("UPDATE employees SET password_hash = ?, must_change_password = 0 WHERE employee_id = ?",
                (hash_password(new_password), employee_id))
    con.commit()
    audit.log(con, employee_id, "password_changed", "employee", employee_id)


def set_theme(con, employee_id, theme):
    """Remember the employee's light/dark choice."""
    if theme not in ("light", "dark"):
        raise ValueError("Theme must be light or dark.")
    con.execute("UPDATE employees SET theme = ? WHERE employee_id = ?", (theme, employee_id))
    con.commit()
