"""Write one line to the audit log. The database refuses to edit or delete these lines."""


def log(con, employee_id, action, entity_type=None, entity_id=None, details=None):
    con.execute(
        "INSERT INTO audit_logs (employee_id, action, entity_type, entity_id, details) VALUES (?,?,?,?,?)",
        (employee_id, action, entity_type, None if entity_id is None else str(entity_id), details))
    con.commit()
