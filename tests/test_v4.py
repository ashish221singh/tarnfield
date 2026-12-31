"""Independent V4 expectations. Reviewer labels below never enter a broker packet."""

from datetime import date, timedelta
from unittest import TestCase
from uuid import uuid4

from pypdf import PdfReader

from src.evidence import read_mail
from src.packet import report_dates
from src.reader import reader_input
from src.rules import (
    GUIDE,
    ROOT,
    appetite,
    authority,
    blockers,
    effective,
    loss_history,
)
from src.store import Store, connect, initialize

SAMPLES = ROOT / "samples-v4"


class Policy(TestCase):
    def test_pdf_matches_current_clauses(self):
        pdf = PdfReader(ROOT / "config/Tarnfield-guide-v4.pdf")
        self.assertEqual(len(pdf.pages), 3)
        content = [" ".join(p.extract_text().split()) for p in pdf.pages]
        for rule, body in GUIDE["rules"].items():
            page = 0 if rule in GUIDE["confirmed"] else 1 if rule[0] in "SPG" else 2
            self.assertIn(rule + " ", content[page])
            self.assertIn(body, content[page])

    def test_amount_bands(self):
        for amount, band in [
            (0, "unresolved"),
            (None, "unresolved"),
            (10000000, "underwriter"),
            (10000000.01, "senior"),
            (50000000, "senior"),
            (50000000.01, "cuo"),
        ]:
            self.assertEqual(authority(amount, True), band)
        self.assertEqual(authority(10000000, False), "unresolved")
        self.assertEqual(authority(10000000.01, False), "at_least_senior")
        self.assertEqual(authority(50000001, False), "cuo")

    def test_effective_window(self):
        for day in (date(2026, 10, 1), date(2026, 12, 31)):
            self.assertTrue(effective(day))
        for day in (date(2026, 9, 30), date(2027, 1, 1)):
            self.assertFalse(effective(day))

    def test_history_continuity(self):
        end = date(2026, 12, 1)
        start = date(2021, 12, 2)
        split = date(2024, 1, 1)

        def check(periods):
            return loss_history(end, end, end, periods)

        for delta in (-3, 0, 1, 2):
            status = check([(split + timedelta(days=delta), end), (start, split)])
            self.assertEqual(status, "incomplete" if delta == 2 else "period_covered")
        self.assertEqual(check([(start + timedelta(days=1), end)]), "incomplete")
        self.assertEqual(check([(end, start)]), "invalid_dates")
        self.assertEqual(check([]), "unknown")
        self.assertEqual(
            loss_history(end, end, start, [(date(2015, 1, 1), start)]),
            "review_old_period",
        )
        self.assertEqual(loss_history(end, start, end, [(start, end)]), "invalid_dates")
        self.assertEqual(loss_history(end, None, end, [(start, end)]), "unknown")
        self.assertEqual(
            report_dates(
                "Valuation date 01 Dec 2026\nCoverage period 01 Dec 2021 through 01 Dec 2026",
                end,
            )["status"],
            "unknown",
        )

    def test_all_rules_run_even_with_an_unknown(self):
        rows = [
            {
                "address": "New Haven CT",
                "source": "row1",
                "construction": "Frame",
                "sprinklered": None,
            }
        ]
        hits = appetite(
            rows,
            "other_confirmed",
            {"row1": "workshop"},
            "applicant",
            {"occurrence": 2000000, "products_completed": 3000000},
        )
        self.assertCountEqual(
            [x["rule"] for x in hits if x["kind"] == "mandatory_referral"],
            ["S1", "S2", "P1", "P2", "G1", "G2", "G2"],
        )
        self.assertCountEqual(
            [x["rule"] for x in hits if x["kind"] == "verify"], ["G2", "P2"]
        )

    def test_missing_is_not_negative(self):
        for value, expected in [
            (None, "verify"),
            ("Unclear", "verify"),
            ("No", "mandatory_referral"),
            ("Yes", None),
        ]:
            row = {
                "address": "Kent OH",
                "source": "row",
                "construction": "Masonry",
                "sprinklered": value,
            }
            items = appetite(
                [row],
                "restaurant_equipment_distribution",
                {"row": "finished_storage"},
                "customer",
                GUIDE["gl_limit"],
            )
            self.assertEqual([i["kind"] for i in items], [expected] if expected else [])

    def test_limits_independent_and_unknown(self):
        for field in GUIDE["gl_limit"]:
            for delta in (-1, 0, 1):
                hits = appetite(
                    [],
                    "office_furniture_distribution",
                    {},
                    "none",
                    GUIDE["gl_limit"] | {field: GUIDE["gl_limit"][field] + delta},
                )
                self.assertEqual(len(hits), int(delta > 0))
        self.assertEqual(
            appetite(
                [],
                "office_furniture_distribution",
                {},
                "none",
                GUIDE["gl_limit"] | {"umbrella": 2000000},
            )[0]["kind"],
            "verify",
        )

    def test_mail_attachments_match_and_are_separate_from_history(self):
        self.assertEqual(len(list(SAMPLES.glob("*/broker.eml"))), 12)
        self.assertEqual(len(list(SAMPLES.glob("*/replies/*.eml"))), 7)
        for file in SAMPLES.rglob("*.eml"):
            for name, raw in read_mail(file.read_bytes())["attachments"]:
                self.assertEqual(raw, (file.parent / name).read_bytes())
        self.assertEqual(len(list((ROOT / "samples").glob("*/broker.eml"))), 9)


class Review(TestCase):
    def setUp(self):
        db = connect()
        self.addCleanup(db.close)
        db.execute("BEGIN")
        self.addCleanup(db.execute, "ROLLBACK")
        initialize(db)
        self.s = Store(db, "v4-" + str(uuid4()))

    def open(self, ref):
        self.folder = SAMPLES / ref
        self.case, self.rev = self.s.ingest((self.folder / "broker.eml").read_bytes())
        return self.s.assess(self.case, self.rev)

    def reply(self, name):
        self.case, self.rev = self.s.ingest(
            (self.folder / "replies" / (name + ".eml")).read_bytes(),
            case=self.case,
            expected=self.rev,
            confirmed=True,
        )

    def review(self, **changes):
        # Hypothetical human verification. Independently mutate these labels in negative tests.
        d = self.s.assess(self.case, self.rev)
        rows = list(d["exhibits"]["schedules"].values())[-1]
        return {
            "snapshot": d["snapshot"],
            "scope": "package",
            "identity_verified": True,
            "industry": "office_furniture_distribution",
            "uses": {r["source"]: "warehouse" for r in rows},
            "inventory": [(r["address"], r["building"]) for r in rows],
            "values_verified": True,
            "property_loss_review": True,
            "gl_loss_review": True,
            "installer": "none",
        } | changes

    def check(self, review, action="quote", line="package", actor="morgan", **kwargs):
        return self.s.screen(self.case, self.rev, actor, action, line, review, **kwargs)

    def test_cedar_and_grants(self):
        self.open("NCP-215")
        f = self.review()
        self.assertFalse(self.check(f))
        for actor in ("sarah", "alex", "devon", "agent", "riley", "jamie", "unknown"):
            for action in ("quote", "decline", "refer"):
                self.assertTrue(self.check(f, action, actor=actor, recipient="riley"))
        self.assertTrue(self.check(f, "decline"))
        for field in (
            "values_verified",
            "identity_verified",
            "industry",
            "inventory",
            "uses",
            "installer",
            "scope",
            "gl_loss_review",
            "property_loss_review",
        ):
            self.assertTrue(
                self.check({k: v for k, v in f.items() if k != field}), field
            )
        self.assertTrue(self.check(f, as_of=date(2027, 1, 1)))
        with self.assertRaises(ValueError):
            self.check(f, as_of=date(2026, 12, 13))

    def test_named_recipient_and_bands(self):
        for ref, band in [("NCP-204", "senior"), ("RWB-925", "cuo")]:
            self.open(ref)
            f = self.review()
            d = self.s.assess(self.case, 1, f)
            self.assertEqual(d["authority"], band)
            self.assertIn("A1: exceeds quote authority", self.check(f))
            for recipient in (None, "devon", "sarah", "morgan", "unknown"):
                self.assertTrue(self.check(f, "refer", recipient=recipient))
            self.assertEqual(
                bool(self.check(f, "refer", recipient="riley")), band == "cuo"
            )
            self.assertFalse(self.check(f, "refer", recipient="jamie"))
            self.assertEqual(
                bool(blockers("senior", "quote", "package", d)), band == "cuo"
            )
            self.assertTrue(blockers("cuo", "quote", "package", d))
            self.assertFalse(
                blockers("senior", "refer", "package", d, recipient_role="cuo")
            )
            self.assertTrue(
                blockers("senior", "refer", "package", d, recipient_role="senior")
            )

    def test_subcontract_is_mandatory_even_after_specialist_opinion(self):
        self.open("BAS-417")
        f = self.review(installer="subcontract", specialist_review=True)
        d = self.s.assess(self.case, 1, f)
        self.assertEqual(d["authority"], "underwriter")
        self.assertEqual(
            [(i["rule"], i["kind"]) for i in d["issues"]],
            [("G1", "mandatory_referral")],
        )
        self.assertTrue(self.check(f))
        self.assertTrue(blockers("senior", "quote", "package", d))
        self.assertFalse(self.check(f, "refer", recipient="riley"))

    def test_partial_and_complete(self):
        self.open("RWB-841")
        f = self.review(installer="conflicting")
        d = self.s.assess(self.case, 1, f)
        self.assertEqual(
            (d["known_usd"], d["authority"]), ("18500000", "at_least_senior")
        )
        self.assertTrue(any("Canton" in i["reason"] for i in d["issues"]))
        self.reply("01")
        with self.assertRaises(ValueError):
            self.check(f)
        self.assertIsNone(self.s.assess(self.case, 2)["known_usd"])
        d = self.s.assess(
            self.case,
            2,
            self.review(schedule="r2-a1", installer="unclear", gl_loss_review=False),
        )
        self.assertEqual((d["known_usd"], d["authority"]), ("24500000", "senior"))
        self.assertCountEqual([i["rule"] for i in d["issues"]], ["G1", "F1"])
        self.reply("02")
        d = self.s.assess(
            self.case,
            3,
            self.review(schedule="r2-a1", installer="customer", gl_loss_review=False),
        )
        self.assertEqual([i["rule"] for i in d["issues"]], ["F1"])

    def test_incomplete_schedule_cannot_qualify_a_senior_recipient(self):
        self.open("RWB-841")
        f = self.review()
        self.assertTrue(self.check(f, "refer", recipient="riley"))
        self.assertTrue(self.check(f | {"schedule": "bad"}))
        self.assertTrue(self.check(f | {"report": "bad"}))
        self.assertTrue(
            self.check(f, "refer", recipient="jamie", as_of=date(2027, 1, 1))
        )

    def test_farrow_all_three_limits_and_unknown_installation(self):
        self.open("ME-112")
        f = self.review(
            installer="unclear", industry="restaurant_equipment_distribution"
        )
        a = self.s.assess(self.case, 1, f)
        self.assertEqual(a["known_usd"], "6400000")
        self.assertCountEqual(
            [i["rule"] for i in a["issues"] if i["kind"] == "mandatory_referral"],
            ["G2"] * 3,
        )
        self.assertIn("G1", [i["rule"] for i in a["issues"] if i["kind"] == "verify"])
        self.assertFalse(self.check(f, "refer", recipient="riley"))
        self.assertTrue(self.check(f))

    def test_incomplete_location_and_same_city_omission(self):
        self.open("RWB-841")
        self.reply("alternative")
        f = self.review(installer="customer", schedule="r2-a1")
        d = self.s.assess(self.case, 2, f)
        self.assertTrue(d["complete_inventory"])
        f["inventory"].pop(1)
        self.assertFalse(self.s.assess(self.case, 2, f)["complete_inventory"])

    def test_conflict_and_correction(self):
        self.open("BAS-402")
        before = self.review(installer="conflicting")
        items = self.s.assess(self.case, 1, before)["issues"]
        self.assertEqual([(x["kind"], x["rule"]) for x in items], [("verify", "G1")])
        self.reply("installer")
        self.assertFalse(self.check(self.review(installer="customer")))
        self.assertTrue(self.check(self.review(installer="customer"), line="gl"))
        self.assertEqual(len(self.s.packet(self.case, 2)), 2)

    def test_history_replacement(self):
        self.open("NCP-207")
        self.assertEqual(
            self.s.assess(self.case, 1, self.review())["issues"][0]["reason"],
            "stale_issue",
        )
        self.reply("refresh")
        d = self.s.assess(self.case, 2, self.review())
        self.assertIsNone(d["report"])
        self.assertEqual(d["exhibits"]["reports"]["r1-a3"]["status"], "stale_issue")
        self.assertFalse(
            self.s.assess(self.case, 2, self.review(report="r2-a1"))["issues"]
        )

    def test_scoped_and_mixed_exposures(self):
        self.open("ME-115")
        f = self.review(
            inventory=[("17 Park St, Zanesville OH", "1")],
            uses={"r1-a1-p2-2": "finished_storage"},
        )
        d = self.s.assess(self.case, 1, f)
        self.assertFalse(d["complete_inventory"])
        self.assertEqual(d["known_usd"], "20020000")
        self.assertEqual(
            [i["source"] for i in d["issues"] if i["kind"] == "mandatory_referral"],
            ["r1-a1-p2-1"],
        )
        self.assertIn("incomplete", [i["reason"] for i in d["issues"]])
        self.assertTrue(self.check(f, "decline"))

    def test_independent_permissions_and_loss_scope(self):
        self.open("BAS-390")
        f = self.review(
            scope="independent",
            uses={"r1-a2-Locations!A3:G3": "upholstery_manufacturing"},
        )
        for action in ("quote", "decline", "refer"):
            self.assertTrue(self.check(f, action, line="gl", recipient="riley"))
        f.update(split_authorized=True)
        self.assertFalse(self.check(f, line="gl"))
        self.assertTrue(self.check(f | {"gl_loss_review": False}, line="gl"))
        self.assertTrue(self.check(f, line="property"))
        self.assertTrue(self.check(f, "decline", line="property"))
        self.assertEqual(
            self.s.assess(self.case, 1, f)["issues"][0]["kind"], "mandatory_referral"
        )

    def test_reader_manifest(self):
        for ref in sorted(SAMPLES.glob("*/broker.eml")):
            self.open(ref.parent.name)
            payload = reader_input(self.s.snapshot(self.case, 1))
            self.assertEqual(set(payload), {"subject", "revision", "sources"})
            rows = {x["source_id"]: x for x in payload["sources"]}
            self.assertEqual(len(rows), len(payload["sources"]))
            self.assertIn("r1-email", rows)
            if ref.parent.name == "ME-110":
                self.assertEqual(rows["r1-a2-p2"]["kind"], "unreadable")
            if ref.parent.name == "ME-112":
                self.assertEqual(rows["r1-a2"]["kind"], "unreadable")
            if ref.parent.name == "RWB-841":
                self.assertIn("r1-a2-Locations!A7:G7", rows)
                self.reply("unclear")
                nxt = reader_input(self.s.snapshot(self.case, 2))
                self.assertIn(
                    "r2-a1-Locations!A8:G8", {x["source_id"] for x in nxt["sources"]}
                )
                self.assertNotIn("r2-email", rows)

    def test_material_events_invalidate_review(self):
        self.open("ME-110")
        f = self.review()
        self.s.review_document(
            self.case, 1, (1, 2, "2"), "gl", "sarah", "inspected", "Open claim GL-448"
        )
        with self.assertRaises(ValueError):
            self.check(f)
        self.assertEqual(
            self.s.snapshot(self.case, 1)["reviews"][0]["reason"], "Open claim GL-448"
        )
        self.open("RWB-906")
        f = self.review()
        self.assertTrue(self.check(f))
        from src.workflow import Workflow

        w = Workflow(self.s, self.case)
        w.ask(w.view(1)["snapshot"], "sarah", ["history"], "follow")
        with self.assertRaises(ValueError):
            self.check(f)
        self.assertEqual(
            self.s.snapshot(self.case, 1)["deliveries"][0]["operation_id"], "follow"
        )
