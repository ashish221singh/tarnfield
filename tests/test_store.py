from concurrent.futures import ThreadPoolExecutor
from email import policy
from email.parser import BytesParser
from unittest import TestCase
from uuid import uuid4

import psycopg

from src.demo import seed
from src.rules import ROOT
from src.store import Store, connect, initialize
from src.workflow import Workflow

SAMPLES = ROOT / "samples-v4"


class Storage(TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)
        initialize(self.db)
        self.db.execute("BEGIN")
        self.addCleanup(self.db.execute, "ROLLBACK")
        self.s = Store(self.db, "check-" + str(uuid4()))
        self.source = SAMPLES / "RWB-841"
        self.raw = (self.source / "broker.eml").read_bytes()
        self.case, _ = self.s.ingest(self.raw)

    def reply(self, name, rev=1):
        return self.s.ingest(
            (self.source / "replies" / name).read_bytes(),
            case=self.case,
            expected=rev,
            confirmed=True,
        )

    def test_seed_and_replay(self):
        seed(self.s)
        seed(self.s)
        for table, total in [
            ("cases", 12),
            ("documents", 32),
            ("staff", 6),
            ("inbox", 12),
            ("events", 12),
        ]:
            self.assertEqual(
                len(
                    self.s.query(f"SELECT * FROM {table} WHERE workspace=%s").fetchall()
                ),
                total,
            )
        exceptions = self.s.query(
            """SELECT c.subject FROM documents d JOIN cases c
                ON d.workspace=c.workspace AND c.id=d.case_id WHERE d.workspace=%s
                AND (d.problem IS NOT NULL OR d.evidence ? 'manual_pages')"""
        ).fetchall()
        self.assertCountEqual(
            [d["subject"][:6] for d in exceptions], ["ME-112", "ME-110"]
        )
        self.assertEqual(self.s.ingest(self.raw), (self.case, 1))
        with self.assertRaises(ValueError):
            self.s.ingest(self.raw + b"\r\n")

    def test_history(self):
        before = self.s.packet(self.case, 1)
        self.reply("01.eml")
        self.assertEqual(self.reply("01.eml"), (self.case, 2))
        with self.assertRaises(ValueError):
            self.reply("alternative.eml", 2)
        self.reply("02.eml", 2)
        self.assertEqual(self.s.packet(self.case, 1), before)
        self.assertEqual(len(self.s.packet(self.case, 3)), 3)
        with self.assertRaises(ValueError):
            self.s._lock(self.case, 1)
        for table in ["events", "inbox", "documents"]:
            with (
                self.assertRaises(psycopg.errors.RaiseException),
                self.db.transaction(),
            ):
                self.s.query(f"DELETE FROM {table} WHERE workspace=%s")

    def test_isolation(self):
        other = Store(self.db, "second-" + str(uuid4()))
        with self.assertRaises(ValueError):
            other.packet(self.case, 1)
        c, _ = other.ingest(self.raw)
        self.assertNotEqual(c, self.case)
        with self.assertRaises(ValueError):
            self.s.ingest(
                (self.source / "replies/01.eml").read_bytes(),
                case=c,
                expected=1,
                confirmed=True,
            )
        with self.assertRaises(ValueError):
            self.s.ingest(
                (self.source / "replies/01.eml").read_bytes(),
                case=self.case,
                expected=1,
            )

    def test_unsupported(self):
        msg = BytesParser(policy=policy.default).parsebytes(self.raw)
        msg.replace_header("Message-ID", "<different@demo.example>")
        msg.add_attachment(
            b"unknown",
            maintype="application",
            subtype="octet-stream",
            filename="scan.bin",
        )
        case, rev = self.s.ingest(msg.as_bytes())
        doc = self.s.packet(case, rev)[0]["files"][-1]
        self.assertIsNone(doc["evidence"])
        self.assertIn("Manual review", doc["problem"])

    def test_delivery(self):
        broker = {
            "to": "lee@ridgeway.example",
            "kind": "clarify",
            "text": "Please confirm.",
        }
        args = (self.case, 1, "broker", "a", "sarah")
        for bad in [
            dict(broker, to="someone@else.example"),
            dict(broker, kind="indicate"),
        ]:
            with self.assertRaises(ValueError):
                self.s.deliver(*args, bad)
        with self.assertRaises(ValueError):
            self.s.deliver(*args, broker)
        w = Workflow(self.s, self.case)
        token = w.view(1)["snapshot"]
        self.assertTrue(w.ask(token, "sarah", ["schedule"], "a"))
        self.assertFalse(w.ask(token, "sarah", ["schedule"], "a"))
        with self.assertRaises(ValueError):
            w.ask(token, "sarah", ["installer"], "a")
        with self.assertRaises(ValueError):
            self.s.deliver(*args, dict(broker, text="Changed"))
        self.reply("alternative.eml")
        with self.assertRaises(ValueError):
            self.s.deliver(self.case, 1, "broker", "b", "sarah", broker)
        for op in ["first", "second"]:
            self.s.deliver(
                self.case,
                2,
                "policy",
                op,
                "morgan",
                {"reference": "RWB-841", "note": op},
            )
        self.assertEqual(
            len(
                self.s.query("SELECT * FROM policy_links WHERE workspace=%s").fetchall()
            ),
            1,
        )
        self.assertEqual(
            len(self.s.query("SELECT * FROM deliveries WHERE workspace=%s").fetchall()),
            3,
        )

    def test_scanned_continuation(self):
        raw = (SAMPLES / "ME-110/broker.eml").read_bytes()
        case, rev = self.s.ingest(raw)
        form, loss = self.s.packet(case, rev)[0]["files"]
        self.assertIn("$12,000,000", form["evidence"]["pages"]["2"])
        self.assertEqual(loss["evidence"]["manual_pages"], ["2"])
        self.assertIn("No reported claims", loss["evidence"]["pages"]["1"])
        self.assertNotIn("2", loss["evidence"]["pages"])
        event = self.s.query(
            "SELECT details FROM events WHERE workspace=%s AND case_id=%s", case
        ).fetchone()
        self.assertEqual(event["details"]["manual_review"], [2])
        self.assertEqual(self.s.ingest(raw), (case, rev))

        def screen():
            token = self.s.assess(case, rev)["snapshot"]
            return self.s.screen(
                case,
                rev,
                "morgan",
                "quote",
                "gl",
                {
                    "snapshot": token,
                    "identity_verified": True,
                    "scope": "independent",
                    "split_authorized": True,
                    "industry": "office_furniture_distribution",
                    "gl_loss_review": True,
                    "installer": "customer",
                },
            )

        source = (1, 2, "2")
        for wrong in [
            ((1, 2, "1"), "sarah", "Page 1"),
            (source, "agent", "Checked"),
            (source, "sarah", "   "),
        ]:
            with self.assertRaises(ValueError):
                self.s.review_document(
                    case, rev, wrong[0], "gl", wrong[1], "inspected", wrong[2]
                )
        self.s.review_document(
            case,
            rev,
            source,
            "property",
            "sarah",
            "irrelevant",
            "Page 2 covers only GL",
        )
        self.assertEqual(screen(), ["F1: gl review required (page 2) [r1-a2]"])
        self.s.review_document(
            case,
            rev,
            source,
            "gl",
            "sarah",
            "inspected",
            "GL-448 remains open, gross incurred USD 10,000.",
        )
        self.assertFalse(screen())
        with self.assertRaises(psycopg.errors.RaiseException), self.db.transaction():
            self.s.query("DELETE FROM document_reviews WHERE workspace=%s")

    def test_damaged_attachment(self):
        case, rev = self.s.ingest((SAMPLES / "ME-112/broker.eml").read_bytes())
        form, loss = self.s.packet(case, rev)[0]["files"]
        for finding, replacement in [
            ("inspected", None),
            ("replaced", (1, 1)),
            ("replaced", (2, 2)),
        ]:
            with self.assertRaises(ValueError):
                self.s.review_document(
                    case,
                    rev,
                    (1, 2, "file"),
                    "gl",
                    "sarah",
                    finding,
                    "Checked",
                    replacement=replacement,
                )
        self.assertIn("Indiana", form["evidence"]["pages"]["1"])
        self.assertIsNone(loss["evidence"])
        self.assertIn("damaged PDF", loss["problem"])
        saved = self.s.query(
            "SELECT original FROM documents WHERE workspace=%s AND case_id=%s AND ordinal=2",
            case,
        ).fetchone()
        self.assertEqual(
            saved["original"], (SAMPLES / "ME-112/experience.pdf").read_bytes()
        )
        errors = self.s.screen(
            case,
            rev,
            "morgan",
            "quote",
            "package",
            {"scope": "package", "snapshot": self.s.assess(case, rev)["snapshot"]},
        )
        self.assertIn("F1: property review required (file) [r1-a2]", errors)
        self.assertIn("F1: gl review required (file) [r1-a2]", errors)

    def test_received_replacement_is_not_self_verifying(self):
        folder = SAMPLES / "ME-112"
        case, _ = self.s.ingest((folder / "broker.eml").read_bytes())
        self.s.ingest(
            (folder / "replies/resend.eml").read_bytes(),
            case=case,
            expected=1,
            confirmed=True,
        )
        report = self.s.packet(case, 2)[1]["files"][0]
        self.assertIn("GL-772", report["evidence"]["pages"]["1"])

        def checks():
            return self.s.screen(
                case,
                2,
                "morgan",
                "quote",
                "package",
                {"scope": "package", "snapshot": self.s.assess(case, 2)["snapshot"]},
            )

        flag = "F1: gl review required (file) [r1-a2]"
        self.assertIn(flag, checks())
        self.s.review_document(
            case,
            2,
            (1, 2, "file"),
            "gl",
            "sarah",
            "replaced",
            "Broker replaced GL loss history. GL-772 is open.",
            replacement=(2, 1),
        )
        self.assertNotIn(flag, checks())
        self.assertIn("F1: property review required (file) [r1-a2]", checks())
        self.assertIn("F1: Verify claims and review any open losses [r2-a1]", checks())
        self.assertTrue(self.s.packet(case, 1)[0]["files"][1]["problem"])

    def test_uncertain_amendment_invalidates_old_screen(self):
        self.reply("unclear.eml")
        with self.assertRaises(ValueError):
            self.s.screen(self.case, 1, "underwriter", "quote", "property", {})
        errors = self.s.screen(
            self.case,
            2,
            "morgan",
            "quote",
            "property",
            {
                "scope": "independent",
                "snapshot": self.s.assess(self.case, 2)["snapshot"],
            },
        )
        self.assertIn(
            "D2: Confirm active schedule and risk locations [schedule]", errors
        )


class Parallel(TestCase):
    def test_simultaneous_retries(self):
        ws = "race-" + str(uuid4())
        raw = (SAMPLES / "NCP-204/broker.eml").read_bytes()
        with connect() as db:
            initialize(db)
            Store(db, ws)

        def attempt(_):
            with connect() as db:
                store = Store(db, ws)
                case, rev = store.ingest(raw)
                return case, store.deliver(
                    case,
                    rev,
                    "policy",
                    "same",
                    "morgan",
                    {"reference": "NCP-204", "note": "test"},
                )

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(attempt, range(2)))
        self.assertEqual(results[0][0], results[1][0])
        self.assertEqual(sum(x[1] for x in results), 1)
