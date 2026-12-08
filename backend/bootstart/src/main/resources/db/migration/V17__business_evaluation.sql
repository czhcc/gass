-- Immutable scenario evaluation revisions. Existing scenarios/runs start without a Stage 7 contract.
CREATE TABLE scenario_evaluation (
    scenario_id TEXT NOT NULL REFERENCES scenario(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL CHECK (revision > 0),
    contract_json TEXT NOT NULL CHECK (JSON_VALID(contract_json)),
    PRIMARY KEY (scenario_id, revision)
);

-- Run owns an exact copy; scenario edits or removal cannot change its evaluation.
ALTER TABLE simulation_run ADD COLUMN business_evaluation_json TEXT
    CHECK (business_evaluation_json IS NULL OR JSON_VALID(business_evaluation_json));
