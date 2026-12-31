from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import TestCase
from uuid import uuid4

import psycopg

from src.rules import ROOT
from src.store import Store, connect, initialize
from src.workflow import Workflow

SAMPLES = ROOT / "samples-v4"
MANUAL = "Manual first read in local exercise. No live agent run."
QUOTE = "Verified the full building schedule and reviewed the claims histories for both lines."


def attestation(store, case, rev, **override):
    a = store.assess(case, rev)
    schedule = override.get("schedule", a["schedule"])
    report = override.get("report", a["report"])
    rows = a["exhibits"]["schedules"].get(schedule, [])
    facts = {
        "identity_verified": True,
        "scope": "package",
        "requests": {"package": "terms"},
        "inventory": [[r["address"], r["building"]] for r in rows],
        "industry": "office_furniture_distribution",
        "values_verified": True,
        "uses": {r["source"]: "warehouse" for r in rows},
        "installer": "none",
        "property_loss_review": bool(report),
        "gl_loss_review": bool(report),
    } | override
    sources = ["r1-email", "r1-a1-p1", schedule if schedule != "r1-a1" else "r1-a1-p2"]
    if report:
        sources.append(report + "-p1")
    if rev > 1:
        sources.append(f"r{rev}-email")
    return facts, sources


class Actions(TestCase):
    def setUp(self):
        db = connect()
        self.addCleanup(db.close)
        initialize(db)
        db.execute("BEGIN")
        self.addCleanup(db.execute, "ROLLBACK")
        self.s = Store(db, "workflow-" + str(uuid4()))

    def load(self, ref):
        self.path = SAMPLES / ref
        self.case, self.rev = self.s.ingest((self.path / "broker.eml").read_bytes())
        self.w = Workflow(self.s, self.case)

    def reply(self, key):
        _, self.rev = self.s.ingest(
            (self.path / "replies" / (key + ".eml")).read_bytes(),
            case=self.case,
            expected=self.rev,
            confirmed=True,
        )

    def view(self):
        return self.w.view(self.rev)

    def t(self):
        return self.view()["snapshot"]

    def review(self, actor="sarah", **overrides):
        facts, sources = attestation(self.s, self.case, self.rev, **overrides)
        self.w.review(
            self.t(),
            actor,
            facts,
            sources,
            "Checked the email, application and attached exhibits.",
        )

    def act(self, action, who="morgan", recipient=None, line="package"):
        return self.w.decide(
            self.t(),
            who,
            line,
            action,
            QUOTE
            if action == "quote"
            else "Checked the applicable referral rule and evidence.",
            recipient=recipient,
            manual_reason=MANUAL,
        )

    def test_failed_agent_is_recorded_with_manual_review(self):
        from src.checks import prepare

        self.load("NCP-215")
        prepared = prepare(self.s, self.case, 1)
        self.w.record_failure(prepared, "offline-failure")
        self.review()
        with self.assertRaisesRegex(ValueError, "Refresh"):
            self.w.record_failure(prepared, "late")
        seq = self.act("quote")
        decision = self.w.audit("alex", seq)
        self.assertEqual(
            decision["recommendation"]["details"]["reason"], "execution_failed"
        )
        self.assertEqual(
            decision["decision"]["details"]["evidence"]["manual_reason"], MANUAL
        )

    def test_cedar_authority_and_record(self):
        self.load("NCP-215")
        self.review()
        for who in ("sarah", "riley", "jamie", "alex", "devon", "superflow"):
            with self.assertRaises(ValueError):
                self.act("quote", who)
        with self.assertRaises(ValueError):
            self.act("decline")
        with self.assertRaises(ValueError):
            self.w.decide(
                self.t(), "morgan", "package", "quote", " ", manual_reason=MANUAL
            )
        with self.assertRaises(ValueError):
            self.w.decide(self.t(), "morgan", "package", "quote", QUOTE)
        with self.assertRaises(ValueError):
            self.w.respond(self.t(), "morgan", "package", "pretend")
        seq = self.act("quote")
        self.assertEqual(self.view()["responses"], {})
        self.w.respond(self.t(), "morgan", "package", "send")
        self.assertEqual(
            self.view()["requests"]["package"]["status"], "terms_due_in_policy_system"
        )
        with self.assertRaises(ValueError):
            self.w.respond(self.t(), "morgan", "package", "again")
        with self.assertRaises(ValueError):
            self.act("refer", recipient="riley")
        d = self.w.audit("alex", seq)
        self.assertEqual(d["policy"]["details"]["verified_usd"], "10000000")
        self.assertEqual(d["decision"]["details"]["reason"], QUOTE)
        self.assertEqual(d["decision"]["details"]["evidence"]["manual_reason"], MANUAL)
        self.assertEqual(d["guide"]["version"], "v4")
        self.assertEqual(d["deliveries"], [])
        before = self.t()
        self.assertEqual(self.w.inspections("alex"), [])
        for actor, number in [
            ("sarah", seq),
            ("morgan", seq),
            ("alex", -1),
            ("alex", d["review"]["sequence"]),
        ]:
            with self.assertRaises(ValueError):
                self.w.finish_inspection(actor, number)
        saved = self.w.finish_inspection("alex", seq)
        self.assertEqual([i["decision"] for i in saved], [seq])
        self.assertEqual(self.w.finish_inspection("alex", seq), saved)
        self.assertEqual(self.w.audit("alex", seq), d)
        self.assertEqual(self.t(), before)
        with self.assertRaises(ValueError):
            self.w.audit("sarah", seq)
        with self.assertRaises(psycopg.Error), self.s.db.transaction():
            self.s.query(
                "UPDATE events SET actor='riley' WHERE workspace=%s AND sequence=%s",
                seq,
            )

    def test_elmstead_two_answers(self):
        self.load("RWB-841")
        start = self.view()["received"]
        self.w.ask(self.t(), "sarah", ["installer", "schedule"], "ask")
        with self.assertRaises(ValueError):
            self.w.ask(self.t(), "sarah", ["schedule"], "repeat")
        with self.assertRaises(ValueError):
            self.w.resolve(self.t(), "sarah", "installer", "r1-email", "Old note")
        self.reply("01")
        import json

        from src import checks

        def ledger():
            return json.loads(
                checks.prepare(self.s, self.case, self.rev)["trigger"]["checks"]
            )["clarification_state"]

        self.assertEqual(ledger()["installer"]["status"], "awaiting_response")
        self.assertEqual(ledger()["schedule"]["status"], "review_candidate")
        with self.assertRaises(ValueError):
            self.w.resolve(
                self.t(), "sarah", "installer", "r2-a1", "Schedule proves who contracts"
            )
        self.assertEqual(set(self.view()["questions"]), {"installer", "schedule"})
        self.w.resolve(
            self.t(), "sarah", "schedule", "r2-a1", "Replacement includes Canton"
        )
        self.assertEqual(list(self.view()["questions"]), ["installer"])
        self.assertEqual(ledger()["schedule"]["status"], "verified_by_reviewer")
        self.review(
            schedule="r2-a1", installer="unknown", requests={"package": "interest"}
        )
        stale = self.t()
        self.reply("02")
        self.assertIsNone(self.view()["review"])
        with self.assertRaises(ValueError):
            self.w.decide(
                stale,
                "morgan",
                "package",
                "refer",
                "Review total",
                recipient="riley",
                manual_reason=MANUAL,
            )
        self.w.resolve(
            self.t(), "sarah", "installer", "r3-email", "Customer contracts directly"
        )
        self.review(
            schedule="r2-a1", installer="customer", requests={"package": "interest"}
        )
        self.assertEqual(self.view()["questions"], {})
        self.assertEqual(start, self.view()["received"])
        with self.assertRaisesRegex(ValueError, "exceeds quote"):
            self.act("quote")
        seq = self.act("refer", recipient="riley")
        self.assertEqual(self.view()["broker_owner"], "morgan")
        self.assertEqual(self.view()["owners"]["package"], "riley")
        self.assertEqual(len(self.w.audit("alex", seq)["deliveries"]), 1)
        self.w.respond(self.t(), "morgan", "package", "answer")
        self.assertEqual(
            self.view()["responses"]["package"]["details"]["outcome"], "interest"
        )
        with self.assertRaises(ValueError):
            self.act("quote", "riley")
        self.w.accept(self.t(), "riley", "package", "I will review the total")
        self.act("quote", "riley")
        self.assertEqual(
            self.w.audit("alex", seq)["decision"]["details"]["action"], "refer"
        )

    def test_farrow_parallel_work_and_replacement(self):
        self.load("ME-112")
        self.w.ask(self.t(), "sarah", ["history"], "resend")
        self.review(industry="restaurant_equipment_distribution")
        with self.assertRaises(ValueError):
            self.act("quote")
        seq = self.act("refer", recipient="riley")
        self.w.accept(self.t(), "riley", "package", "Review limits with original terms")
        with self.assertRaises(ValueError):
            self.act("decline", "riley")
        before = self.w.audit("alex", seq)
        self.reply("resend")
        self.assertEqual(self.view()["owners"]["package"], "riley")
        with self.assertRaises(ValueError):
            self.act("decline", "riley")
        for coverage in ("property", "gl"):
            self.s.review_document(
                self.case,
                2,
                (1, 2, "file"),
                coverage,
                "sarah",
                "replaced",
                "Reviewed carrier copy",
                replacement=(2, 1),
            )
        self.w.resolve(
            self.t(),
            "sarah",
            "history",
            "r2-a1-p1",
            "Readable report, claim remains open",
        )
        self.review(industry="restaurant_equipment_distribution")
        with self.assertRaisesRegex(ValueError, "G2"):
            self.act("quote", "riley")
        decline = self.act("decline", "riley")
        d = self.w.audit("alex", decline)
        self.assertEqual(len(d["decision"]["details"]["decline_grant"]["grounds"]), 3)
        self.assertEqual(
            d["decision"]["details"]["evidence"]["claims"][0]["status"], "Open"
        )
        self.assertEqual(
            len(d["decision"]["details"]["evidence"]["document_reviews"]), 2
        )
        self.assertEqual(before, self.w.audit("alex", seq))
        self.assertEqual(
            before["policy"]["details"]["policy_id"],
            d["policy"]["details"]["policy_id"],
        )

    def test_harbor_cuo_only(self):
        self.load("RWB-925")
        self.review()
        for recipient in ("devon", "morgan", "riley", None):
            with self.assertRaises(ValueError):
                self.act("refer", recipient=recipient)
        self.act("refer", recipient="jamie")
        self.w.accept(self.t(), "jamie", "package", "Review above senior limit")
        with self.assertRaises(ValueError):
            self.act("quote", "jamie")

    def test_low_value_exception_and_correction(self):
        self.load("BAS-417")
        self.review(installer="none")
        old = self.t()
        self.review("morgan", installer="subcontract")
        with self.assertRaisesRegex(ValueError, "Refresh"):
            self.w.decide(
                old, "morgan", "package", "quote", QUOTE, manual_reason=MANUAL
            )
        with self.assertRaisesRegex(ValueError, "G1"):
            self.act("quote")
        seq = self.act("refer", recipient="riley")
        audit = self.w.audit("alex", seq)
        self.assertEqual(
            [
                e["details"]["facts"]["installer"]
                for e in audit["history"]
                if e["kind"] == "review"
            ],
            ["none", "subcontract"],
        )

    def test_no_protected_fields_or_cross_case_evidence(self):
        self.load("NCP-215")
        facts, src = attestation(self.s, self.case, 1)
        for extra in [
            {"authority": "cuo"},
            {"split_authorized": True},
            {"known_usd": "1"},
            {"values_verified": "yes"},
        ]:
            with self.assertRaises(ValueError):
                self.w.review(self.t(), "sarah", facts | extra, src, "Changed")
        for who in ("jamie", "superflow", "alex", "devon", "riley"):
            with self.assertRaises(ValueError):
                self.w.review(self.t(), who, facts, src, "Trying to change facts")
        with self.assertRaises(ValueError):
            self.w.review(self.t(), "sarah", facts, src + ["r4-email"], "Fabricated")
        with self.assertRaises(ValueError):
            self.w.ask(self.t(), "sarah", ["We decline this application."], "deny")
        with self.assertRaises(ValueError):
            self.w.ask(self.t(), "alex", ["installer"], "deny")

    def test_separate_interest_and_terms(self):
        self.load("NCP-207")
        kwargs = {
            "scope": "independent",
            "requests": {"property": "terms", "gl": "interest"},
        }
        self.review(**kwargs)
        with self.assertRaises(ValueError):
            self.act("refer", recipient="riley", line="property")
        self.w.approve_split(
            self.t(),
            "morgan",
            "r1-email",
            "Your team may handle each line separately.",
            "Both lines eligible for separate handling",
        )
        with self.assertRaisesRegex(ValueError, "D1"):
            self.act("quote", line="gl")
        self.w.respond(self.t(), "morgan", "gl", "interest")
        self.assertEqual(list(self.view()["responses"]), ["gl"])
        self.reply("refresh")
        self.review(report="r2-a1", **kwargs)
        self.w.approve_split(
            self.t(),
            "morgan",
            "r1-email",
            "Your team may handle each line separately.",
            "Checked the updated evidence",
        )
        self.act("refer", recipient="riley", line="property")
        self.act("quote", line="gl")
        self.assertEqual(self.view()["owners"]["property"], "riley")

    def test_split_inspection_queue_tracks_each_record_across_refreshes(self):
        from src import desk

        self.load("NCP-207")
        self.reply("refresh")
        self.review(
            report="r2-a1",
            scope="independent",
            requests={"property": "terms", "gl": "interest"},
        )
        self.w.approve_split(
            self.t(),
            "morgan",
            "r1-email",
            "Your team may handle each line separately.",
            "Checked the updated evidence",
        )
        prop = self.act("refer", recipient="riley", line="property")

        def refresh():
            return desk.describe(self.s, desk.roster(self.s)[0], "alex")

        self.w.finish_inspection("alex", prop)
        self.assertTrue(refresh()["inspectionStatus"]["done"])
        gl = self.act("quote", line="gl")
        snapshot = self.t()
        for _ in range(2):
            row = refresh()
            self.assertEqual(row["todo"]["alex"], "Inspect general liability quote")
            self.assertEqual(row["inspectionStatus"]["finished"], 1)
            self.assertEqual(row["inspectionStatus"]["pending"], [gl])
        for _ in range(2):
            self.w.finish_inspection("alex", gl)
            row = refresh()
            self.assertNotIn("alex", row["todo"])
            self.assertEqual(row["action"], "Inspection complete")
            self.assertEqual(row["inspectionStatus"]["finished"], 2)
            self.assertFalse(row["complete"])
            self.assertEqual(self.t(), snapshot)

    def test_different_question_allowed_while_pending(self):
        self.load("RWB-906")
        self.w.ask(self.t(), "sarah", ["history"], "a")
        self.w.ask(self.t(), "sarah", ["installer"], "b")
        self.assertEqual(set(self.view()["questions"]), {"history", "installer"})

    def test_unknown_building_use_requires_partial_handoff(self):
        self.load("NCP-215")
        for values in ({}, {"unknown"}, {"fabricated"}):
            facts, sources = attestation(self.s, self.case, self.rev)
            facts["uses"] = {key: next(iter(values)) for key in facts["uses"] if values}
            with self.assertRaisesRegex(ValueError, "building use"):
                self.w.review(
                    self.t(), "sarah", facts, sources, "Checking the submitted uses."
                )
        self.review(uses={}, values_verified=False)
        with self.assertRaises(ValueError):
            self.act("quote")

    def test_amendment_preserves_prior_decision(self):
        self.load("BAS-402")
        self.review(installer="subcontract")
        self.act("refer", recipient="riley")
        self.w.accept(self.t(), "riley", "package", "Review G1")
        old = self.act("decline", "riley")
        self.reply("installer")
        self.assertFalse(self.view()["decisions"])
        self.review(installer="customer")
        with self.assertRaises(ValueError):
            self.act("decline", "riley")
        new = self.act("quote", "riley")
        self.assertEqual(len(self.w.audit("alex", old)["messages"]), 1)
        self.assertEqual(len(self.w.audit("alex", new)["messages"]), 2)

    def test_partial_response_does_not_count_as_approval(self):
        self.load("NCP-215")
        self.w.ask(self.t(), "sarah", ["building"], "q")
        self.review()
        self.assertIsNone(self.view()["first_broker_answer"])
        with self.assertRaisesRegex(ValueError, "outstanding"):
            self.act("quote")
        self.assertFalse(self.view()["decisions"])

    def test_second_line_after_new_evidence_preserves_first_response(self):
        self.load("NCP-207")
        kwargs = {
            "scope": "independent",
            "requests": {"property": "terms", "gl": "interest"},
        }
        self.review(**kwargs)
        call = (
            "morgan",
            "r1-email",
            "Your team may handle each line separately.",
            "Checked eligibility",
        )
        self.w.approve_split(self.t(), *call)
        self.w.respond(self.t(), "morgan", "gl", "early")
        self.act("refer", recipient="riley", line="property")
        first = self.view()["first_broker_answer"]
        self.reply("refresh")
        self.review(report="r2-a1", **kwargs)
        self.w.approve_split(self.t(), *call)
        self.assertEqual(self.view()["first_broker_answer"], first)
        self.assertEqual(self.view()["owners"]["property"], "riley")

    def test_manual_page_still_holds_the_file(self):
        self.load("ME-110")
        self.review()
        with self.assertRaisesRegex(ValueError, "F1"):
            self.act("quote")
        self.s.review_document(
            self.case, 1, (1, 2, "2"), "gl", "sarah", "inspected", "Found open GL claim"
        )
        self.assertIsNone(self.view()["review"])

    def test_policy_error_rolls_back_outcome(self):
        from unittest.mock import patch

        self.load("NCP-215")
        self.review()
        log = self.s._event

        def fail(case, rev, kind, actor, details):
            if kind == "policy_recorded":
                raise RuntimeError("Stand-in unavailable")
            return log(case, rev, kind, actor, details)

        with patch.object(self.s, "_event", fail), self.assertRaises(RuntimeError):
            self.act("quote")
        self.assertFalse(self.view()["decisions"])
        self.assertFalse(
            self.s.query("SELECT 1 FROM policy_links WHERE workspace=%s").fetchone()
        )
        self.act("quote")


class Concurrency(TestCase):
    def test_two_reviewers_one_outcome(self):
        ws = "concurrent-" + str(uuid4())
        with connect() as db:
            initialize(db)
            s = Store(db, ws)
            case, rev = s.ingest((SAMPLES / "NCP-215/broker.eml").read_bytes())
            w = Workflow(s, case)
            w.review(
                w.view(rev)["snapshot"],
                "sarah",
                *attestation(s, case, rev),
                "Checked packet",
            )
            token = w.view(rev)["snapshot"]
        start = Barrier(2)

        def attempt(_):
            with connect() as db:
                workflow = Workflow(Store(db, ws), case)
                start.wait(timeout=5)
                try:
                    return workflow.decide(
                        token, "morgan", "package", "quote", QUOTE, manual_reason=MANUAL
                    )
                except ValueError as exc:
                    self.assertIn("Refresh", str(exc))
                    return None

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(attempt, range(2)))
        self.assertEqual(sum(bool(x) for x in results), 1)
        with connect() as db:
            events = Workflow(Store(db, ws), case).view(rev)["decisions"]
            self.assertEqual(len(events), 1)
