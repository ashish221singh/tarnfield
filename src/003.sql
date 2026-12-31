-- Separate reviewer questions from the authoritative underwriting event stream.
CREATE TABLE copilot_turns (
    workspace text NOT NULL,
    case_id uuid NOT NULL,
    revision integer NOT NULL,
    guide text NOT NULL REFERENCES guides,
    at_event bigint NOT NULL,
    actor text NOT NULL,
    turn bigint GENERATED ALWAYS AS IDENTITY,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    execution text NOT NULL,
    question text NOT NULL,
    response jsonb NOT NULL,
    PRIMARY KEY(workspace,case_id,revision,guide,at_event,actor,turn),
    UNIQUE(workspace,execution),
    FOREIGN KEY(workspace,case_id,revision) REFERENCES inbox,
    FOREIGN KEY(workspace,actor) REFERENCES staff
);
CREATE TRIGGER preserve BEFORE UPDATE OR DELETE ON copilot_turns
    FOR EACH ROW EXECUTE FUNCTION preserve_history();
