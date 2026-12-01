ALTER TABLE simulation_run ADD COLUMN reasoning_limits_json TEXT;

CREATE TABLE simulation_agent_request (
    run_id TEXT NOT NULL REFERENCES simulation_run(id) ON DELETE CASCADE,
    request_id TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    rule_revision INTEGER NOT NULL,
    request_json TEXT NOT NULL,
    merge_window INTEGER,
    due_time INTEGER NOT NULL,
    priority INTEGER NOT NULL,
    created_sequence INTEGER NOT NULL,
    enqueue_order INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','RUNNING','WAITING_INPUT','COMPLETED','FAILED','CANCELLED')),
    round INTEGER,
    claimed_sequence INTEGER,
    lease_sequence INTEGER,
    completed_sequence INTEGER,
    input_version INTEGER,
    coverage_revision INTEGER,
    attempts INTEGER NOT NULL DEFAULT 0,
    failures INTEGER NOT NULL DEFAULT 0,
    resume_after_sequence INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, request_id),
    UNIQUE (run_id, round)
);

CREATE INDEX simulation_agent_request_due
    ON simulation_agent_request (run_id, status, due_time, priority DESC, enqueue_order);

CREATE TABLE simulation_agent_request_source (
    run_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    source_key TEXT NOT NULL,
    source_run_id TEXT NOT NULL,
    source_sequence INTEGER NOT NULL,
    recorded_sequence INTEGER NOT NULL,
    PRIMARY KEY (run_id, source_key),
    FOREIGN KEY (run_id, request_id) REFERENCES simulation_agent_request(run_id, request_id) ON DELETE CASCADE
);
