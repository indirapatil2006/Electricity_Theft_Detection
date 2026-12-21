"""Who may see which page and do which action. Checked on the server side, never only in the menu."""

ALL_PAGES = [
    "Dashboard", "Screening", "Dataset Upload", "Analysis History", "Customer Management",
    "Inspection Management", "Reports", "Notifications", "Audit Logs", "User Management", "Settings",
]

PAGES = {
    "administrator": ALL_PAGES,
    "data_analyst": ["Dashboard", "Screening", "Dataset Upload", "Analysis History", "Customer Management",
                     "Reports", "Notifications", "Settings"],
    "inspection_officer": ["Dashboard", "Customer Management", "Inspection Management",
                           "Notifications", "Settings"],
    "supervisor": ["Dashboard", "Screening", "Analysis History", "Customer Management", "Inspection Management",
                   "Reports", "Notifications", "Settings"],
}

# Only an inspection officer can record an inspection outcome. Nobody else, not even an administrator,
# so "theft confirmed" always comes from a person who inspected.
ACTIONS = {
    "upload_dataset": {"administrator", "data_analyst"},
    "run_analysis": {"administrator", "data_analyst"},
    "remove_dataset": {"administrator", "data_analyst"},
    "view_screening": {"administrator", "data_analyst", "supervisor"},
    "view_benchmark_labels": {"administrator", "data_analyst"},
    "generate_report": {"administrator", "data_analyst", "supervisor"},
    "assign_inspection": {"administrator", "supervisor"},
    "submit_inspection_outcome": {"inspection_officer"},
    "request_reinspection": {"inspection_officer", "supervisor"},
    "approve_reinspection": {"administrator", "supervisor"},
    "view_audit_log": {"administrator"},
    "manage_users": {"administrator"},
}


def allowed_pages(role: str) -> list:
    return list(PAGES.get(role, []))


def can(role: str, action: str) -> bool:
    return role in ACTIONS.get(action, set())


def require(role: str, action: str):
    """Call this before doing something sensitive. Raises PermissionError if the role may not."""
    if not can(role, action):
        raise PermissionError(f"The role '{role}' is not allowed to {action.replace('_', ' ')}.")
