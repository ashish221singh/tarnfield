-- The same one-active-run constraint protects intake, reply and Copilot.
ALTER TABLE intake_jobs
    ADD COLUMN kind text NOT NULL DEFAULT 'intake' CHECK(kind IN ('intake','reply','copilot')),
    ADD COLUMN actor text,
    ADD COLUMN client_id uuid,
    ADD COLUMN stages jsonb NOT NULL DEFAULT '[]',
    ADD CONSTRAINT request_once UNIQUE(workspace,client_id);
CREATE TABLE worker_health (
    singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
    seen timestamptz NOT NULL DEFAULT clock_timestamp(),
    live boolean NOT NULL
);
CREATE TABLE execution_usage (
    job bigint NOT NULL REFERENCES intake_jobs,
    workspace text NOT NULL REFERENCES workspaces,
    started timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX usage_time ON execution_usage (started);
