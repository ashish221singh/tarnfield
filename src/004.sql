-- Only queued work needs a durable copy of the inputs. Release it on claim.
CREATE TABLE intake_jobs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace text NOT NULL REFERENCES workspaces,
    ref text NOT NULL,
    status text NOT NULL CHECK (status IN ('queued','running','done','failed','interrupted')),
    progress jsonb,
    message bytea,
    exhibits jsonb,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK ((status='queued') = (message IS NOT NULL)),
    CHECK (status='queued' OR exhibits IS NULL)
);
CREATE UNIQUE INDEX active_workspace ON intake_jobs(workspace) WHERE status IN ('queued','running');
