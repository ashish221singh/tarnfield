-- One human attestation per unresolved source, coverage and active case revision.
CREATE TABLE document_reviews (
    workspace text NOT NULL,
    case_id uuid NOT NULL,
    revision integer NOT NULL,
    source_revision integer NOT NULL CHECK(source_revision <= revision),
    ordinal integer NOT NULL,
    part text NOT NULL,
    coverage text NOT NULL CHECK(coverage IN ('property','gl')),
    actor text NOT NULL,
    finding text NOT NULL CHECK(finding IN ('inspected','irrelevant','replaced')),
    reason text NOT NULL CHECK(length(trim(reason)) > 0),
    replacement_revision integer,
    replacement_ordinal integer,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(workspace,case_id,revision,source_revision,ordinal,part,coverage),
    FOREIGN KEY(workspace,case_id,revision) REFERENCES inbox,
    FOREIGN KEY(workspace,case_id,source_revision,ordinal) REFERENCES documents,
    FOREIGN KEY(workspace,case_id,replacement_revision,replacement_ordinal) REFERENCES documents,
    FOREIGN KEY(workspace,actor) REFERENCES staff,
    CHECK((finding='replaced') = (replacement_revision IS NOT NULL)),
    CHECK((finding='replaced') = (replacement_ordinal IS NOT NULL)),
    CHECK(replacement_revision > source_revision AND replacement_revision <= revision)
);
CREATE TRIGGER preserve BEFORE UPDATE OR DELETE ON document_reviews
    FOR EACH ROW EXECUTE FUNCTION preserve_history();
