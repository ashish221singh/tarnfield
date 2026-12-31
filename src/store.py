"""Workspace-scoped foundation for synthetic cases. All effects are local."""

import os
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .evidence import DamagedPDF, case_subject, index, read_mail, table
from .packet import dossier, evaluate
from .rules import GUIDES, ROOT, STAFF, at_receipt, blockers


def connect():
    if os.getenv("TARNFIELD_HOSTED") == "1" and os.getenv("DATABASE_URL"):
        return psycopg.connect(
            os.environ["DATABASE_URL"],
            connect_timeout=8,
            row_factory=dict_row,
            autocommit=True,
            options="-c search_path=tarnfield -c timezone=America/New_York",
        )
    if os.getenv("TARNFIELD_HOSTED") == "1":
        raise RuntimeError("DATABASE_URL required")
    return psycopg.connect(
        host=str(ROOT / ".local"),
        port=55482,
        dbname="postgres",
        user="tarnfield",
        row_factory=dict_row,
        autocommit=True,
        options="-c search_path=tarnfield -c timezone=America/New_York",
    )


def initialize(db):
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(7401,1)")
        if not db.execute("SELECT to_regclass('tarnfield.guides') AS t").fetchone()[
            "t"
        ]:
            db.execute(Path(__file__).with_name("001.sql").read_text())
        if not db.execute(
            "SELECT to_regclass('tarnfield.document_reviews') AS t"
        ).fetchone()["t"]:
            db.execute(Path(__file__).with_name("002.sql").read_text())
        if not db.execute(
            "SELECT to_regclass('tarnfield.copilot_turns') AS t"
        ).fetchone()["t"]:
            db.execute(Path(__file__).with_name("003.sql").read_text())
        if not db.execute(
            "SELECT to_regclass('tarnfield.intake_jobs') AS t"
        ).fetchone()["t"]:
            db.execute(Path(__file__).with_name("004.sql").read_text())
        if not db.execute(
            "SELECT to_regclass('tarnfield.decision_inspections') AS t"
        ).fetchone()["t"]:
            db.execute(Path(__file__).with_name("005.sql").read_text())
        if not db.execute(
            "SELECT to_regclass('tarnfield.worker_health') AS t"
        ).fetchone()["t"]:
            db.execute(Path(__file__).with_name("006.sql").read_text())
        for guide in GUIDES.values():
            db.execute(
                "INSERT INTO guides VALUES (%s,%s) ON CONFLICT DO NOTHING",
                (guide["version"], Jsonb(guide)),
            )
            stored = db.execute(
                "SELECT body FROM guides WHERE version=%s", (guide["version"],)
            ).fetchone()
            if stored["body"] != guide:
                raise ValueError("Give changed rules a new version")


class Store:
    def __init__(self, db, workspace):
        self.db, self.ws = db, workspace
        with db.transaction():
            db.execute(
                "INSERT INTO workspaces VALUES (%s) ON CONFLICT DO NOTHING",
                (workspace,),
            )
            for p in STAFF:
                db.execute(
                    "INSERT INTO staff VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (workspace, p["id"], p["name"], p["role"], p["team"]),
                )

    def query(self, sql, *args):
        return self.db.execute(sql, (self.ws, *args))

    def _event(self, case, rev, kind, actor, details):
        return self.query(
            "INSERT INTO events(workspace,case_id,revision,kind,actor,details) VALUES (%s,%s,%s,%s,%s,%s) RETURNING sequence",
            case,
            rev,
            kind,
            actor,
            Jsonb(details),
        ).fetchone()["sequence"]

    def _lock(self, case, rev):
        row = self.query(
            "SELECT * FROM cases WHERE workspace=%s AND id=%s FOR UPDATE", case
        ).fetchone()
        if not row or row["revision"] != rev or row["guide"] not in GUIDES:
            raise ValueError("Refresh case and current guide")
        return row

    def ingest(self, raw, *, indexed=None, case=None, expected=None, confirmed=False):
        message = read_mail(raw)
        upload = None
        if indexed is not None:
            from .uploads import adapt

            upload = adapt(message, indexed)
        mid = message["mid"]
        with self.db.transaction():
            # Serialise demo inbox imports within a workspace, including concurrent replays.
            self.query(
                "SELECT id FROM workspaces WHERE id=%s FOR NO KEY UPDATE"
            ).fetchone()
            existing = self.query(
                "SELECT * FROM inbox WHERE workspace=%s AND message_id=%s", mid
            ).fetchone()
            if existing:
                if existing["raw_message"] != raw or (
                    case is not None and existing["case_id"] != case
                ):
                    raise ValueError("Message ID collision")
                return existing["case_id"], existing["revision"]
            if case is None:
                policy = at_receipt(message["received"])
                # Uncovered receipts can store source material only. The last
                # guide is a reference for the FK, never authority to act.
                if policy is None:
                    if not (upload and upload.get("policy_pending")):
                        raise ValueError("No effective guide for this receipt")
                    policy = max(GUIDES.values(), key=lambda g: g["effective"][1])
                if message["parent"]:
                    raise ValueError("Match the reply first")
                case = self.query(
                    """INSERT INTO cases(workspace,subject,assistant,owner,guide)
                           VALUES (%s,%s,'sarah','morgan',%s) RETURNING id""",
                    case_subject(message),
                    policy["version"],
                ).fetchone()["id"]
                rev = 1
            else:
                self._lock(case, expected)
                parent = self.query(
                    """SELECT sender FROM inbox WHERE workspace=%s AND case_id=%s
                                  AND message_id=%s AND revision=%s""",
                    case,
                    message["parent"],
                    expected,
                ).fetchone()
                if (
                    confirmed is not True
                    or not parent
                    or message["sender"] != parent["sender"]
                ):
                    raise ValueError("Confirm thread, sender and applicant")
                rev = expected + 1
            self.query(
                "UPDATE cases SET revision=revision+1 WHERE workspace=%s AND id=%s",
                case,
            )
            self.query(
                "INSERT INTO inbox VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                case,
                rev,
                mid,
                message["sender"],
                message["parent"] or None,
                message["received"],
                message["body"],
                raw,
            )
            failures = []
            for n, (name, data) in enumerate(message["attachments"], 1):
                try:
                    content = indexed[n - 1] if upload else index(name, data)
                    if "cells" in content:
                        table(content)
                    if content.get("manual_pages"):
                        failures.append(n)
                    extracted = Jsonb(content)
                    problem = None
                except DamagedPDF:
                    extracted = None
                    problem = (
                        "Manual review required (damaged PDF, obtain a readable copy)"
                    )
                    failures.append(n)
                except Exception as err:  # noqa: BLE001 - quarantine a single failed document
                    extracted = None
                    problem = f"Manual review required ({type(err).__name__})"
                    failures.append(n)
                self.query(
                    "INSERT INTO documents VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    case,
                    rev,
                    n,
                    name,
                    data,
                    extracted,
                    problem,
                )
            self._event(
                case,
                rev,
                "received",
                "inbox",
                {
                    "message_id": mid,
                    "manual_review": failures,
                    **({"upload": upload} if upload else {}),
                },
            )
            return case, rev

    def packet(self, case, revision):
        """Read-only evidence for one historical revision. No labels or later messages."""
        messages = self.query(
            """SELECT revision,received,sender,body,message_id FROM inbox
                    WHERE workspace=%s AND case_id=%s AND revision<=%s ORDER BY revision""",
            case,
            revision,
        ).fetchall()
        if len(messages) != revision or not messages:
            raise ValueError("Unknown revision")
        for msg in messages:
            msg["received"] = msg["received"].isoformat()
            msg["files"] = self.query(
                """SELECT ordinal,filename,evidence,problem FROM documents
                    WHERE workspace=%s AND case_id=%s AND revision=%s ORDER BY ordinal""",
                case,
                msg["revision"],
            ).fetchall()
        return messages

    @staticmethod
    def _unreadable(packet):
        for message in packet:
            for doc in message["files"]:
                pages = (doc["evidence"] or {}).get("manual_pages", [])
                for part in ["file"] if doc["problem"] else pages:
                    yield message["revision"], doc["ordinal"], part

    def review_document(
        self,
        case,
        revision,
        source,
        coverage,
        actor,
        finding,
        reason,
        *,
        replacement=None,
    ):
        """Trusted local human review fixture. No disposition or approval rights."""
        with self.db.transaction():
            row = self._lock(case, revision)
            if actor not in (row["assistant"], row["owner"]) or not reason.strip():
                raise ValueError("Assigned reviewer and reason required")
            packet = self.packet(case, revision)
            if source not in self._unreadable(packet) or coverage not in (
                "property",
                "gl",
            ):
                raise ValueError("Check source and coverage")
            if finding == "replaced":
                reports = dossier(packet)["reports"]
                readable = {
                    (m["revision"], doc["ordinal"])
                    for m in packet
                    for doc in m["files"]
                    if m["revision"] > source[0]
                    and doc["evidence"]
                    and not doc["evidence"].get("manual_pages")
                    and coverage
                    in reports.get(f"r{m['revision']}-a{doc['ordinal']}", {}).get(
                        "lines", []
                    )
                }
                if replacement not in readable:
                    raise ValueError("Check replacement evidence")
            elif replacement is not None or not (
                finding == "irrelevant"
                or (finding == "inspected" and source[2] != "file")
            ):
                raise ValueError("Check review finding")
            self.query(
                """INSERT INTO document_reviews
                    (workspace,case_id,revision,source_revision,ordinal,part,coverage,actor,
                    finding,reason,replacement_revision,replacement_ordinal)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                case,
                revision,
                *source,
                coverage,
                actor,
                finding,
                reason,
                *(replacement or (None, None)),
            )
            self._event(
                case,
                revision,
                "document_review",
                actor,
                {"source": source, "coverage": coverage, "finding": finding},
            )

    def snapshot(self, case, revision):
        """Consistent current reader context, including same-revision human events."""
        with self.db.transaction():
            row = self._lock(case, revision)
            packet = self.packet(case, revision)
            latest = self.query(
                "SELECT max(sequence) AS sequence FROM events WHERE workspace=%s AND case_id=%s",
                case,
            ).fetchone()["sequence"]
            reviews = self.query(
                """SELECT revision,source_revision,ordinal,part,coverage,actor,finding,reason,
                            replacement_revision,replacement_ordinal,recorded_at::text
                            FROM document_reviews WHERE workspace=%s AND case_id=%s
                            ORDER BY recorded_at,source_revision,ordinal,part,coverage""",
                case,
            ).fetchall()
            deliveries = self.query(
                """SELECT revision,operation_id,actor,payload,sent::text,channel
                          FROM deliveries WHERE workspace=%s AND case_id=%s ORDER BY sent,operation_id""",
                case,
            ).fetchall()
            meta = self.query(
                "SELECT details->'upload' as upload FROM events WHERE workspace=%s AND case_id=%s AND revision=1 AND kind='received' LIMIT 1",
                case,
            ).fetchone()
            return {
                **({"upload": meta["upload"]} if meta and meta["upload"] else {}),
                "subject": row["subject"],
                "owner": row["owner"],
                "assistant": row["assistant"],
                "guide": row["guide"],
                "revision": revision,
                "sequence": latest,
                "messages": packet,
                "reviews": reviews,
                "deliveries": deliveries,
            }

    def assess(self, case, revision, review=None, *, as_of=None):
        """Simulation uses latest inbound date unless an explicit review date is supplied."""
        snap = self.snapshot(case, revision)
        token = [self.ws, str(case), snap["guide"], revision, snap["sequence"]]
        if review and review.get("snapshot") != token:
            raise ValueError("Refresh human evidence review")
        packet = snap["messages"]
        day = as_of or datetime.fromisoformat(packet[-1]["received"]).date()
        result = evaluate(packet, review or {}, day, guide=GUIDES[snap["guide"]])
        result["snapshot"] = token
        result["review_day"] = day.isoformat()
        reviewed = {
            (r["source_revision"], r["ordinal"], r["part"], r["coverage"])
            for r in snap["reviews"]
            if r["revision"] == revision
        }
        for rev, ordinal, part in self._unreadable(packet):
            for coverage in ("property", "gl"):
                if (rev, ordinal, part, coverage) not in reviewed:
                    label = "file" if part == "file" else "page " + part
                    result["issues"].append(
                        {
                            "rule": "F1",
                            "kind": "verify",
                            "scope": coverage,
                            "source": f"r{rev}-a{ordinal}",
                            "reason": f"{coverage} review required ({label})",
                        }
                    )
        return result

    def screen(
        self, case, revision, actor, action, line, review, *, recipient=None, as_of=None
    ):
        """Human feasibility check only. Identity and grants come from the local roster."""
        with self.db.transaction():
            row = self._lock(case, revision)
            if actor != row["owner"]:
                return ["H1: assigned underwriter required"]
            staff = {
                s["id"]: s["role"]
                for s in self.query(
                    "SELECT id,role FROM staff WHERE workspace=%s"
                ).fetchall()
            }
            assessment = self.assess(case, revision, review, as_of=as_of)
            return blockers(
                staff.get(actor),
                action,
                line,
                assessment,
                recipient_role=staff.get(recipient),
            )

    def deliver(self, case, revision, channel, operation, actor, payload):
        """Administrative notes only. Broker delivery requires a typed workflow action."""
        if channel != "policy":
            raise ValueError("Use the controlled broker workflow")
        with self.db.transaction():
            self.query("SELECT id FROM workspaces WHERE id=%s FOR UPDATE").fetchone()
            previous = self.query(
                """SELECT case_id,revision,channel,actor,payload FROM deliveries
                       WHERE workspace=%s AND operation_id=%s""",
                operation,
            ).fetchone()
            if previous:
                if previous != {
                    "case_id": case,
                    "revision": revision,
                    "channel": channel,
                    "actor": actor,
                    "payload": payload,
                }:
                    raise ValueError("Operation already used for another payload")
                return False
            row = self._lock(case, revision)
            if (
                actor != row["owner"]
                or set(payload) != {"reference", "note"}
                or payload["reference"] != row["subject"].split(" | ")[0]
                or not payload["note"].strip()
            ):
                raise ValueError("Only the owner may send an administrative note")
            self.query(
                "INSERT INTO policy_links(workspace,case_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                case,
            )
            self.query(
                """INSERT INTO deliveries(workspace,case_id,revision,channel,operation_id,actor,payload)
                          VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                case,
                revision,
                channel,
                operation,
                actor,
                Jsonb(payload),
            )
            self._event(
                case, revision, "simulated_" + channel, actor, {"operation": operation}
            )
            return True
