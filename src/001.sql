CREATE SCHEMA tarnfield;
SET LOCAL search_path = tarnfield;
CREATE TABLE guides (
    version text PRIMARY KEY,
    body jsonb NOT NULL
);
CREATE TABLE workspaces (
    id text PRIMARY KEY
);
CREATE TABLE staff (
    workspace text REFERENCES workspaces,
    id text NOT NULL,
    name text NOT NULL,
    role text NOT NULL,
    team text NOT NULL,
    PRIMARY KEY(workspace,id)
);
CREATE TABLE cases (
    workspace text REFERENCES workspaces,
    id uuid DEFAULT gen_random_uuid(),
    subject text NOT NULL,
    assistant text NOT NULL,
    owner text NOT NULL,
    revision integer NOT NULL DEFAULT 0 CHECK(revision>=0),
    guide text NOT NULL REFERENCES guides,
    PRIMARY KEY(workspace,id),
    FOREIGN KEY(workspace,assistant) REFERENCES staff,
    FOREIGN KEY(workspace,owner) REFERENCES staff
);
CREATE TABLE inbox (
    workspace text NOT NULL,
    case_id uuid NOT NULL,
    revision integer NOT NULL CHECK(revision>0),
    message_id text NOT NULL,
    sender text NOT NULL,
    parent text,
    received timestamptz NOT NULL,
    body text NOT NULL,
    raw_message bytea NOT NULL,
    PRIMARY KEY(workspace,case_id,revision),
    UNIQUE(workspace,message_id),
    UNIQUE(workspace,case_id,message_id),
    FOREIGN KEY(workspace,case_id) REFERENCES cases,
    FOREIGN KEY(workspace,case_id,parent) REFERENCES inbox(workspace,case_id,message_id)
);
CREATE TABLE documents (
    workspace text NOT NULL,
    case_id uuid NOT NULL,
    revision integer NOT NULL,
    ordinal integer NOT NULL,
    filename text NOT NULL,
    original bytea NOT NULL,
    evidence jsonb,
    problem text,
    PRIMARY KEY(workspace,case_id,revision,ordinal),
    FOREIGN KEY(workspace,case_id,revision) REFERENCES inbox,
    CHECK ((evidence IS NULL) <> (problem IS NULL))
);
CREATE TABLE assessments (
    workspace text NOT NULL,
    case_id uuid NOT NULL,
    revision integer NOT NULL,
    run_id uuid DEFAULT gen_random_uuid(),
    guide text REFERENCES guides NOT NULL,
    model text NOT NULL,
    prompt_version text NOT NULL,
    report jsonb NOT NULL,
    created timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(workspace,case_id,revision,run_id),
    FOREIGN KEY(workspace,case_id,revision) REFERENCES inbox
);
CREATE TABLE events (
    workspace text NOT NULL,
    case_id uuid NOT NULL,
    revision integer NOT NULL,
    sequence bigint GENERATED ALWAYS AS IDENTITY,
    kind text NOT NULL,
    actor text NOT NULL,
    details jsonb NOT NULL,
    created timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(workspace,case_id,sequence),
    FOREIGN KEY(workspace,case_id,revision) REFERENCES inbox
);
-- Local policy-system stand-in. Each delivery has a stable key and immutable payload.
CREATE TABLE policy_links (
    workspace text NOT NULL,
    case_id uuid NOT NULL,
    policy_id uuid NOT NULL DEFAULT gen_random_uuid(),
    PRIMARY KEY(workspace,case_id),
    UNIQUE(workspace,policy_id),
    FOREIGN KEY(workspace,case_id) REFERENCES cases
);
CREATE TABLE deliveries (
    workspace text NOT NULL,
    case_id uuid NOT NULL,
    revision integer NOT NULL,
    channel text NOT NULL CHECK(channel IN ('broker','policy')),
    operation_id text NOT NULL,
    actor text NOT NULL,
    payload jsonb NOT NULL,
    sent timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(workspace,operation_id),
    FOREIGN KEY(workspace,case_id,revision) REFERENCES inbox,
    FOREIGN KEY(workspace,actor) REFERENCES staff
);
CREATE FUNCTION preserve_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Append a new record instead of editing history';
END; $$;
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['guides','inbox','documents','assessments','events','deliveries','policy_links']
    LOOP
        EXECUTE format('CREATE TRIGGER preserve BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION preserve_history()',t);
    END LOOP;
END; $$;
