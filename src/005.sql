-- Independent of the underwriting sequence. Opening a record is read-only.
CREATE TABLE decision_inspections (
    workspace text NOT NULL,
    case_id uuid NOT NULL,
    decision bigint NOT NULL,
    actor text NOT NULL,
    completed timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(workspace,case_id,decision,actor),
    FOREIGN KEY(workspace,case_id,decision) REFERENCES events,
    FOREIGN KEY(workspace,actor) REFERENCES staff
);
CREATE TRIGGER preserve BEFORE UPDATE OR DELETE ON decision_inspections
    FOR EACH ROW EXECUTE FUNCTION preserve_history();
