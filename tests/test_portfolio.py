"""Exercise the simulated mailbox through real ingestion, checks and review boundaries."""

import json
from copy import deepcopy
from unittest import TestCase
from uuid import uuid4

from src import checks, desk, intake, scenarios
from src.store import Store, connect, initialize
from src.workflow import Workflow, clarification_copy
from tests.test_checks import synthetic_read


class Portfolio(TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)
        self.db.execute("BEGIN")
        self.addCleanup(self.db.execute, "ROLLBACK")
        initialize(self.db)

    def load(self, ref):
        self.s = Store(self.db, "test-" + uuid4().hex)
        self.case, self.rev = self.s.ingest(scenarios.original(ref))
        self.w = Workflow(self.s, self.case)
        return self.snapshot()

    def snapshot(self):
        return self.s.snapshot(self.case, self.rev)

    def check_contract(self):
        t = checks.prepare(self.s, self.case, self.rev)["trigger"]
        raw = json.loads(t["reader_input"])
        self.assertTrue(
            any(
                "Account interview" in entry.get("text", "") for entry in raw["sources"]
            )
        )
        self.assertNotIn("topic", raw)
        self.assertNotIn("path", raw)
        self.assertNotIn("summary", raw)
        read = synthetic_read(t)
        for c in json.loads(t["checks"])["claims"]:
            obs = next(
                o for o in read["observations"] if c["source"] in o["source_refs"]
            )
            if not any(
                c["claim"] in x["value"]
                for x in read["observations"]
                if c["source"] in x["source_refs"]
            ):
                read["observations"].append(
                    obs
                    | {
                        "id": c["source"] + c["claim"],
                        "value": f"{c['claim']} {c['status']} paid {c['paid']} outstanding {c['outstanding']} incurred {c['incurred']}",
                    }
                )
        result = checks.replay(t, read)
        self.assertTrue(result["can_prepare"], result["reason"])

    def test_mailbox_manifests(self):
        for sample in scenarios.library():
            ref = sample["id"]
            with self.subTest(ref=ref):
                snap = self.load(ref)
                self.check_contract()
                row = desk.roster(self.s)[0]
                view = desk.describe(self.s, row, "sarah", True)
                self.assertEqual(view["contact"], sample["contact"])
                self.assertNotIn("\r", view["due"])
                self.assertEqual(sample["reply"], bool(view["replies"]))
                self.assertEqual(view["topics"], intake.hints(snap)["topics"])
                self.assertIn("sarah", view["todo"])
                self.assertNotIn(sample["path"], json.dumps(view))
                self.assertEqual(
                    set(scenarios.STORIES[ref]["replies"]),
                    {
                        p.stem
                        for p in (scenarios.FOLDER / ref / "replies").glob("*.eml")
                    },
                )

    def test_replies(self):
        for ref, info in scenarios.STORIES.items():
            paths = [[]]
            found = set()
            while paths:
                path = paths.pop()
                with self.subTest(ref=ref, path=path):
                    snap = self.load(ref)
                    topics = intake.hints(snap)["topics"]
                    if topics:
                        self.w.ask(
                            self.w.view(1)["snapshot"], "sarah", topics, "request"
                        )
                    for key in path:
                        raw = scenarios.reply_bytes(ref, snap, key)
                        self.case, self.rev = self.s.ingest(
                            raw, case=self.case, expected=self.rev, confirmed=True
                        )
                        snap = self.snapshot()
                    for key in scenarios.replies(ref, snap):
                        self.assertNotIn(key, found)
                        found.add(key)
                        paths.append([*path, key])
                    if not path:
                        continue
                    self.check_contract()
                    view = desk.describe(self.s, desk.roster(self.s)[0], "sarah", True)
                    self.assertTrue(view["state"]["questions"])
                    match = intake.replacement(snap)
                    if path[-1] in ("resend", "clear"):
                        self.assertTrue(match)
                        for line in ["gl", "property"]:
                            self.s.review_document(
                                self.case,
                                self.rev,
                                match[0],
                                line,
                                "sarah",
                                "replaced",
                                "Carrier sent a readable statement for both lines.",
                                replacement=match[1],
                            )
                    if path[-1] == "unclear":
                        self.assertFalse(any(view["answers"].values()))
                        continue
                    self.assertTrue(any(view["answers"].values()))
                    for topic, keys in view["answers"].items():
                        if keys:
                            self.w.resolve(
                                self.w.view(self.rev)["snapshot"],
                                "sarah",
                                topic,
                                next(iter(keys)),
                                "Verified the latest document and broker correspondence.",
                            )
                    if not scenarios.replies(ref, snap):
                        self.assertFalse(self.w.view(self.rev)["questions"])
            self.assertEqual(found, set(info["replies"]))

    def test_uncatalogued_submission_through_the_desk(self):
        from email import policy
        from email.parser import BytesParser
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from scripts import generate
        from src import copilot

        ref = "QA-" + uuid4().hex[:9].upper()
        name = "Greenbridge Fixtures Inc"
        case = (
            ref,
            name,
            "Sam Edison",
            "Independent Commercial Partners",
            "10:18",
            23,
            "Office furniture distribution and boxed storage",
            "Customers contract directly with independent installers.",
            "Packaged cabinets on fixed shelving.",
            "Please review both lines. The carrier has not confirmed closure of the injury claim.",
            [
                (
                    "14",
                    "K",
                    "5 Industrial Rd, Athens OH",
                    3319000,
                    660000,
                    "Masonry",
                    "Yes",
                ),
                ("26", "F", "9 Hill St, Dublin OH", 1445000, 319000, "Frame", "No"),
            ],
            [("G-8543", "14 Sep 2025 Visitor injury", "Open", 6100, 13300)],
        )
        with TemporaryDirectory() as temp, patch.object(generate, "ROOT", Path(temp)):
            generate.emit(case)
            msg = BytesParser(policy=policy.default).parsebytes(
                (Path(temp) / ref / "broker.eml").read_bytes()
            )
        self.s = Store(self.db, "test-" + uuid4().hex)
        msg.replace_header(
            "Subject",
            f"Property and liability review for a different applicant [{ref}]",
        )
        with self.assertRaises(ValueError):
            self.s.ingest(msg.as_bytes())
        msg.replace_header(
            "Subject", f"Property and liability review for {name} [{ref}]"
        )
        self.case, self.rev = self.s.ingest(msg.as_bytes())
        with patch.object(
            scenarios, "_threads", side_effect=AssertionError("Catalogue lookup")
        ):
            view = desk.describe(self.s, desk.roster(self.s)[0], "sarah", True)
        self.assertEqual(view["name"], name)
        self.assertEqual(view["id"], ref)
        self.assertEqual(
            view["checks"]["schedules"]["r1-a2"]["subtotal_usd"], "5743000"
        )
        self.assertEqual(view["checks"]["claims"][0]["status"], "Open")
        self.assertEqual(view["replies"], {})
        trigger = checks.prepare(self.s, self.case, self.rev)["trigger"]
        self.assertNotIn("path", json.loads(trigger["reader_input"]))
        packet = copilot.packet(
            self.snapshot(),
            view,
            "sarah",
            "What is the carrier status?",
            [],
            store=self.s,
        )
        self.assertTrue(any("G-8543" in s["text"] for s in packet["sources"]))

    def test_facts_control_suggestions(self):
        snap = self.load("BAS-402")
        original = intake.hints(snap)
        changed = deepcopy(snap)
        changed["subject"] = "TEST-976 | Unlisted case | Property + GL"
        self.assertEqual(original, intake.hints(changed))
        self.assertIn("installer", original["topics"])
        changed["subject"] = snap["subject"]
        msg = changed["messages"][0]
        msg["body"] = (
            "Customers contract directly with the installer. Please quote both lines.\n\nDana King\nAgency | Synthetic exercise"
        )
        after = intake.hints(changed)
        self.assertEqual(after["installer"], "customer")
        self.assertNotIn("installer", after["topics"])
        self.assertEqual(after["package"], "terms")
        self.assertNotEqual(clarification_copy(snap), clarification_copy(changed))
