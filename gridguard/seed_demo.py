"""Create clearly labelled DEMO accounts for the college demonstration.

    python -m gridguard.seed_demo                       create the demo accounts (passwords shown once)
    python -m gridguard.seed_demo --reset EMAIL         give one account a new password

These are not real electricity-board employees. Each password is random and is printed only once.
"""
import sys

from . import employees
from .db import init_db
from .security import generate_password

DEMO = [
    ("admin@gridguard.demo", "Demo Administrator", "administrator"),
    ("analyst@gridguard.demo", "Demo Data Analyst", "data_analyst"),
    ("supervisor@gridguard.demo", "Demo Supervisor", "supervisor"),
    ("officer1@gridguard.demo", "Demo Inspection Officer 1", "inspection_officer"),
    ("officer2@gridguard.demo", "Demo Inspection Officer 2", "inspection_officer"),
]


def main(argv):
    con = init_db()
    if len(argv) == 2 and argv[0] == "--reset":
        password = generate_password()
        employees.reset_password(con, argv[1], password, must_change=False)
        print(f"New password for {argv[1]}:  {password}")
        return
    made = []
    for email, name, role in DEMO:
        if con.execute("SELECT 1 FROM employees WHERE email = ?", (email,)).fetchone():
            print(f"Already exists, skipped: {email}")
            continue
        password = generate_password()
        employees.create_employee(con, email=email, full_name=name, role=role, password=password,
                                  is_demo=True, must_change=False)
        made.append((email, role, password))
    if made:
        print("\nDemo accounts created. Copy the passwords now, they are not shown again:\n")
        for email, role, password in made:
            print(f"  {role:20s} {email:28s} {password}")
        print("\nForgot one? Run:  python -m gridguard.seed_demo --reset EMAIL")


if __name__ == "__main__":
    main(sys.argv[1:])
