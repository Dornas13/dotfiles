-- Migration 001: initial schema

CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL
);

INSERT INTO schema_version VALUES (1);

CREATE TABLE IF NOT EXISTS proposals (
    id TEXT PRIMARY KEY,
    pergunta TEXT NOT NULL,
    pergunta_normalized TEXT NOT NULL,
    categoria TEXT NOT NULL,
    source TEXT NOT NULL,
    polymarket_id TEXT,
    data_verificacao TEXT NOT NULL,
    proposal_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    locked_at TEXT,
    created_at TEXT NOT NULL,
    submitted_at TEXT,
    failure_reason TEXT,
    CHECK(status IN ('pending','in_progress','submitted','failed','captcha_blocked','skipped'))
);

CREATE INDEX IF NOT EXISTS idx_proposals_status ON proposals(status);
CREATE INDEX IF NOT EXISTS idx_proposals_created_at ON proposals(created_at);

CREATE TABLE IF NOT EXISTS circuit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL CHECK(event_type IN ('dom_error','captcha','success','network_error')),
    occurred_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_circuit_events_occurred_at ON circuit_events(occurred_at DESC);

CREATE TABLE IF NOT EXISTS run_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_type TEXT NOT NULL,
    run_date TEXT NOT NULL,
    proposals_generated INTEGER,
    proposals_submitted INTEGER,
    proposals_failed INTEGER,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    error TEXT
);
