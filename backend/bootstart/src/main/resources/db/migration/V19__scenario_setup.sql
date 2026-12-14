-- 场景配置仅在新入口创建时写入。分支保留初态副本，复制重跑使用独立提交键。
CREATE TABLE simulation_setup (
    run_id TEXT PRIMARY KEY REFERENCES simulation_run(id) ON DELETE CASCADE,
    request_key TEXT UNIQUE,
    draft_json TEXT NOT NULL CHECK (JSON_VALID(draft_json)),
    revisions_json TEXT NOT NULL CHECK (JSON_VALID(revisions_json)),
    initial_sequence INTEGER
);
