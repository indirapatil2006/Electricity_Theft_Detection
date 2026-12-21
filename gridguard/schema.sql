-- GridGuard AI database (SQLite now, written so it can move to PostgreSQL later).
-- Rules built into the database itself:
--   * one customer = one row, identified by (source_system, external_id), never by dataset
--   * only ONE active inspection per customer at a time
--   * a completed inspection can never be edited; a re-inspection is a NEW row
--   * inspection history and the audit log are append-only (no update, no delete)
--   * "theft confirmed" can only come from an inspection record, never from a prediction

CREATE TABLE IF NOT EXISTS roles (
    role_id INTEGER PRIMARY KEY,
    name    TEXT NOT NULL UNIQUE
);
INSERT OR IGNORE INTO roles (role_id, name) VALUES
    (1, 'administrator'), (2, 'data_analyst'), (3, 'inspection_officer'), (4, 'supervisor');

CREATE TABLE IF NOT EXISTS employees (
    employee_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    email                TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name            TEXT NOT NULL,
    password_hash        TEXT NOT NULL,
    role_id              INTEGER NOT NULL REFERENCES roles(role_id),
    is_active            INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    must_change_password INTEGER NOT NULL DEFAULT 1 CHECK (must_change_password IN (0, 1)),
    theme                TEXT NOT NULL DEFAULT 'light' CHECK (theme IN ('light', 'dark')),
    is_demo_account      INTEGER NOT NULL DEFAULT 0 CHECK (is_demo_account IN (0, 1)),
    created_by           INTEGER REFERENCES employees(employee_id),
    created_at           TEXT NOT NULL DEFAULT (datetime('now')),
    last_login_at        TEXT
);

-- "Remember me": only a hash of the token is stored, never the token itself.
CREATE TABLE IF NOT EXISTS auth_tokens (
    token_hash  TEXT PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(employee_id) ON DELETE CASCADE,
    expires_at  TEXT NOT NULL
);

-- A customer is identified by WHERE the ID comes from plus the ID itself.
CREATE TABLE IF NOT EXISTS customers (
    customer_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    source_system TEXT NOT NULL,            -- 'SGCC' now, a utility name later
    external_id   TEXT NOT NULL,            -- CONS_NO for SGCC
    display_name  TEXT,
    category      TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (source_system, external_id)
);

CREATE TABLE IF NOT EXISTS datasets (
    dataset_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    file_name     TEXT NOT NULL,
    file_sha256   TEXT NOT NULL,
    kind          TEXT NOT NULL CHECK (kind IN ('sgcc_matrix', 'threshold_csv')),
    source_system TEXT NOT NULL,
    n_customers   INTEGER,
    n_days        INTEGER,
    start_date    TEXT,
    has_labels    INTEGER NOT NULL DEFAULT 0 CHECK (has_labels IN (0, 1)),
    uploaded_by   INTEGER NOT NULL REFERENCES employees(employee_id),
    uploaded_at   TEXT NOT NULL DEFAULT (datetime('now')),
    -- "Removing" a dataset only hides it. Its predictions stay, because inspection records point at them.
    is_archived   INTEGER NOT NULL DEFAULT 0 CHECK (is_archived IN (0, 1)),
    archived_at   TEXT,
    archived_by   INTEGER REFERENCES employees(employee_id)
);

-- Benchmark labels (SGCC FLAG) live in their own table so operational screens never see them.
-- The application only lets administrators and analysts read this table.
CREATE TABLE IF NOT EXISTS benchmark_labels (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    flag        INTEGER NOT NULL CHECK (flag IN (0, 1)),
    PRIMARY KEY (dataset_id, customer_id)
);

-- Weekly usage per customer per dataset, stored as one compact blob (float32 values).
CREATE TABLE IF NOT EXISTS consumption_series (
    dataset_id  INTEGER NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    granularity TEXT NOT NULL CHECK (granularity IN ('daily', 'weekly')),
    start_date  TEXT NOT NULL,
    values_blob BLOB NOT NULL,
    PRIMARY KEY (dataset_id, customer_id, granularity)
);

CREATE TABLE IF NOT EXISTS analysis_runs (
    run_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id    INTEGER NOT NULL REFERENCES datasets(dataset_id),
    method        TEXT NOT NULL CHECK (method IN ('xgboost_sgcc', 'threshold_70')),
    model_version TEXT,
    cutoff        REAL,
    run_by        INTEGER NOT NULL REFERENCES employees(employee_id),
    run_at        TEXT NOT NULL DEFAULT (datetime('now')),
    status        TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'completed', 'failed')),
    n_suspicious  INTEGER,
    n_normal      INTEGER,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS predictions (
    prediction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        INTEGER NOT NULL REFERENCES analysis_runs(run_id) ON DELETE CASCADE,
    customer_id   INTEGER NOT NULL REFERENCES customers(customer_id),
    score         REAL,                      -- NULL for the threshold method (it has no score)
    is_suspicious INTEGER NOT NULL CHECK (is_suspicious IN (0, 1)),
    rank_in_run   INTEGER,
    explanation   TEXT,                      -- JSON: top clues that moved the score
    UNIQUE (run_id, customer_id)
);
CREATE INDEX IF NOT EXISTS idx_predictions_customer ON predictions(customer_id);

CREATE TABLE IF NOT EXISTS inspections (
    inspection_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id        INTEGER NOT NULL REFERENCES customers(customer_id),
    prediction_id      INTEGER REFERENCES predictions(prediction_id),
    assigned_to        INTEGER REFERENCES employees(employee_id),
    assigned_by        INTEGER REFERENCES employees(employee_id),
    status             TEXT NOT NULL DEFAULT 'pending'
                       CHECK (status IN ('pending', 'assigned', 'in_progress', 'completed', 'cancelled')),
    scheduled_date     TEXT,
    started_at         TEXT,
    completed_at       TEXT,
    outcome            TEXT CHECK (outcome IN ('theft_confirmed', 'no_theft_found',
                                               'inconclusive', 'further_investigation')),
    remarks            TEXT,
    reinspection_of    INTEGER REFERENCES inspections(inspection_id),
    reinspection_reason TEXT,
    created_at         TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (status <> 'completed' OR outcome IS NOT NULL),
    CHECK (reinspection_of IS NULL OR reinspection_reason IS NOT NULL)
);
-- Only one active inspection per customer.
CREATE UNIQUE INDEX IF NOT EXISTS one_active_inspection
    ON inspections(customer_id) WHERE status IN ('pending', 'assigned', 'in_progress');
CREATE INDEX IF NOT EXISTS idx_inspections_officer ON inspections(assigned_to);

CREATE TRIGGER IF NOT EXISTS completed_inspection_is_final
BEFORE UPDATE ON inspections WHEN OLD.status = 'completed'
BEGIN SELECT RAISE(ABORT, 'A completed inspection cannot be changed. Create a re-inspection instead.'); END;

CREATE TRIGGER IF NOT EXISTS inspections_no_delete
BEFORE DELETE ON inspections
BEGIN SELECT RAISE(ABORT, 'Inspection records cannot be deleted.'); END;

CREATE TABLE IF NOT EXISTS reinspection_requests (
    request_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id  INTEGER NOT NULL REFERENCES customers(customer_id),
    requested_by INTEGER NOT NULL REFERENCES employees(employee_id),
    reason       TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    status       TEXT NOT NULL DEFAULT 'requested' CHECK (status IN ('requested', 'approved', 'rejected')),
    decided_by   INTEGER REFERENCES employees(employee_id),
    requested_at TEXT NOT NULL DEFAULT (datetime('now')),
    decided_at   TEXT
);

-- The timeline shown on each customer profile. Rows are only ever added.
CREATE TABLE IF NOT EXISTS inspection_events (
    event_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id   INTEGER NOT NULL REFERENCES customers(customer_id),
    inspection_id INTEGER REFERENCES inspections(inspection_id),
    event_type    TEXT NOT NULL,
    actor_id      INTEGER REFERENCES employees(employee_id),
    details       TEXT,
    at            TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_events_customer ON inspection_events(customer_id, at);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON inspection_events
BEGIN SELECT RAISE(ABORT, 'Inspection history is append-only.'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON inspection_events
BEGIN SELECT RAISE(ABORT, 'Inspection history is append-only.'); END;

CREATE TABLE IF NOT EXISTS reports (
    report_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id       INTEGER REFERENCES analysis_runs(run_id),
    customer_id  INTEGER REFERENCES customers(customer_id),
    kind         TEXT NOT NULL CHECK (kind IN ('analysis_pdf', 'customer_pdf', 'suspicious_csv', 'inspection_xlsx')),
    file_path    TEXT NOT NULL,
    generated_by INTEGER NOT NULL REFERENCES employees(employee_id),
    generated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS notifications (
    notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id     INTEGER NOT NULL REFERENCES employees(employee_id) ON DELETE CASCADE,
    kind            TEXT NOT NULL,
    message         TEXT NOT NULL,
    customer_id     INTEGER REFERENCES customers(customer_id),
    inspection_id   INTEGER REFERENCES inspections(inspection_id),
    run_id          INTEGER REFERENCES analysis_runs(run_id),
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    read_at         TEXT
);
CREATE INDEX IF NOT EXISTS idx_notifications_employee ON notifications(employee_id, read_at);

CREATE TABLE IF NOT EXISTS audit_logs (
    log_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER REFERENCES employees(employee_id),
    action      TEXT NOT NULL,
    entity_type TEXT,
    entity_id   TEXT,
    details     TEXT,
    at          TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_logs
BEGIN SELECT RAISE(ABORT, 'The audit log is append-only.'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_logs
BEGIN SELECT RAISE(ABORT, 'The audit log is append-only.'); END;

-- Customer-level inspection status, worked out from the records (never typed in by hand).
CREATE VIEW IF NOT EXISTS customer_inspection_status AS
SELECT c.customer_id,
       COALESCE(
         (SELECT i.status FROM inspections i
           WHERE i.customer_id = c.customer_id
             AND i.status IN ('pending', 'assigned', 'in_progress') LIMIT 1),
         CASE
           WHEN EXISTS (SELECT 1 FROM reinspection_requests r
                         WHERE r.customer_id = c.customer_id AND r.status = 'requested')
                THEN 'reinspection_required'
           WHEN EXISTS (SELECT 1 FROM inspections i
                         WHERE i.customer_id = c.customer_id AND i.status = 'completed')
                THEN 'completed'
           ELSE 'not_inspected'
         END) AS status
FROM customers c;
