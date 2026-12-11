-- User confirmation binds a comparison pair and intervention to its original discovery evidence.
CREATE TABLE simulation_scheme_validation (
    parent_id TEXT NOT NULL REFERENCES simulation_run(id) ON DELETE CASCADE,
    command_id TEXT NOT NULL,
    request_json TEXT NOT NULL CHECK(JSON_VALID(request_json)),
    control_id TEXT NOT NULL REFERENCES simulation_run(id) ON DELETE CASCADE,
    scheme_id TEXT NOT NULL REFERENCES simulation_run(id) ON DELETE CASCADE,
    PRIMARY KEY (parent_id,command_id)
);
