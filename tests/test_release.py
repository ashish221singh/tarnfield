"""No network. Public boundaries, positive controls and intentional counterexamples."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from src import checks, copilot, jobs, preparer, reviewer, scenarios, studio
from src.app import app
from src.store import ROOT, Store, connect, initialize
from src.workflow import Workflow


class Verifier(TestCase):
    def fixture(self):
        t = {
            "run_ref": "local",
            "review_input": json.dumps(
                {
                    "targets": [
                        {"key": "a"},
                        {"key": "b", "statement": "No missing locations"},
                    ]
                }
            ),
        }
        out = {
            "reviews": [
                {
                    "key": k,
                    "verdict": "supported",
                    "clause": "",
                    "source_id": "",
                    "explanation": "",
                }
                for k in "ab"
            ]
        }
        node = dict(t, status="completed", output=out)
        return (
            t,
            {
                "execution_id": "proof",
                "status": "success",
                "node_outputs": {
                    "Submission": {"0": [t.copy()]},
                    "Read evidence": {"0": [node]},
                },
            },
            out["reviews"],
        )

    def test_verdict_requires_every_target_and_original_request(self):
        t, run, rows = self.fixture()
        self.assertTrue(reviewer.verify(t, "proof", run)["accepted"])
        rows[1].update(
            verdict="contradicted",
            clause="No missing locations",
            explanation="One site is absent from the schedule.",
        )
        for field, value in [
            ("clause", "Not in draft"),
            ("source_id", "nonexistent"),
            ("explanation", ""),
        ]:
            with patch.dict(rows[1], {field: value}), self.assertRaises(ValueError):
                reviewer.verify(t, "proof", run)
        self.assertFalse(reviewer.verify(t, "proof", run)["accepted"])
        for field, value in [("key", "a"), ("verdict", "yes")]:
            with patch.dict(rows[1], {field: value}), self.assertRaises(ValueError):
                reviewer.verify(t, "proof", run)
        with self.assertRaises(ValueError):
            reviewer.verify(t, "another", run)
        with patch.dict(t, run_ref="other"), self.assertRaises(ValueError):
            reviewer.verify(t, "proof", run)
        rows.pop()
        with self.assertRaises(ValueError):
            reviewer.verify(t, "proof", run)

    def test_no_fallback_to_unchecked_answer(self):
        packet = {"sources": [], "question": "Where?"}
        candidate = {"supported": True, "answer": {"explanation": "private draft"}}
        for value in [TimeoutError(), {"accepted": False}]:
            with patch.object(reviewer, "evaluate", side_effect=[value]):
                result = reviewer.answer(packet, candidate)
                self.assertFalse(result["supported"])
                self.assertNotIn("private draft", json.dumps(result))

    def test_competing_sources_preserve_uncertainty_and_origin(self):
        sources = [
            {"id": "r1-email", "text": "The building may be sprinklered."},
            {
                "id": "r1-a1-p1",
                "text": "There are no automatic sprinklers in the building.",
            },
        ]
        t = {
            "run_ref": "local",
            "question_input": json.dumps(
                {"question": "What protection?", "sources": sources}
            ),
        }
        for text, expected in [
            (
                "The application says there are no automatic sprinklers, while the broker says the building may be sprinklered.",
                True,
            ),
            ("The application says the building has automatic sprinklers.", False),
            ("The broker says the building is sprinklered.", False),
            ("The building has automatic sprinklers.", False),
        ]:
            answer = {
                "status": "supported",
                "explanation": text,
                "citations": [{"id": s["id"], "quote": s["text"]} for s in sources],
            }
            self.assertEqual(copilot.guard(t, answer)["supported"], expected, text)

    def test_injected_business_and_term(self):
        saved = json.loads((ROOT / "config/elmstead-recording.json").read_text())
        t = {
            "run_ref": "local",
            "reader_input": json.dumps(saved["packet"]),
            "checks": json.dumps(saved["checks"]),
        }
        gate = checks.replay(t, saved["reader"])
        for field, value in [
            ("term", "Requested term 01 Feb 2027 to 01 Feb 2031"),
            ("installation responsibility", "Installation or service: Yes"),
        ]:
            item = next(
                x for x in saved["reader"]["observations"] if x["field"] == field
            )
            with patch.dict(item, value=value):
                self.assertFalse(checks.replay(t, saved["reader"])["can_prepare"])
        for reason in [
            "The insured operates a marina.",
            "The broker rules out installation services.",
        ]:
            with patch.dict(saved["preparer"]["findings"][0], reason=reason):
                self.assertFalse(preparer.replay(gate, saved["preparer"])["ready"])


class IntakeJobs(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(app.config, TESTING=True, SEEDED_DEMO=False))
        self.enterContext(
            patch.object(
                studio, "request", side_effect=AssertionError("Network forbidden")
            )
        )
        with connect() as db:
            initialize(db)
            self.ws = "check-" + uuid4().hex
            Store(db, self.ws)

    def test_two_workspaces_reach_inference_together(self):
        barrier = Barrier(2, timeout=10)

        def trial(s, case, rev, report):
            report("running")
            barrier.wait()
            Workflow(s, case)._log(
                rev,
                "agent_report",
                "superflow",
                execution_id="offline",
                reason="insufficient",
                handoff=None,
            )
            return {"ready": False, "reason": "insufficient"}

        def submit(ref):
            c = app.test_client()
            headers = {"X-Tarnfield": "demo"}
            c.post("/api/start", json={}, headers=headers)
            r = c.post("/api/intake", json={"sample": ref}, headers=headers)
            self.assertEqual(r.status_code, 200, r.json)
            return r.json["id"]

        refs = list(scenarios.STORIES)[:2]
        with (
            patch.object(studio, "trial", side_effect=trial),
            ThreadPoolExecutor(2) as pool,
        ):
            self.assertEqual(list(pool.map(submit, refs)), refs)

    def test_interrupted_claim_does_not_repeat_billed_work(self):
        key = jobs.enqueue(self.ws, "test", b"synthetic", None, {"stage": "receive"})
        with self.assertRaises(ValueError):
            jobs.enqueue(self.ws, "test", b"another", None, {})
        with connect() as db:
            db.execute(
                "UPDATE intake_jobs SET status='running',message=NULL WHERE id=%s",
                (key,),
            )
            jobs._execute(key, lambda *_: self.fail("double execution"), True)
            state = db.execute(
                "select status,progress,message,exhibits from intake_jobs where id=%s",
                (key,),
            ).fetchone()
            self.assertEqual(
                state,
                {
                    "status": "interrupted",
                    "progress": None,
                    "message": None,
                    "exhibits": None,
                },
            )

    def test_queued_item_recovered_once(self):
        key = jobs.enqueue(self.ws, "test", b"synthetic", [], {"stage": "receive"})
        seen = []
        for _ in range(2):
            jobs._execute(
                key, lambda db, row, progress: seen.append(row["message"]), True
            )
        self.assertEqual(seen, [b"synthetic"])

    def test_credit_detection_across_provider_stages(self):
        failure = {"status": "failed", "error": "Insufficient credits"}
        with (
            patch.object(studio, "request", return_value=failure),
            self.assertRaises(studio.CapacityError),
        ):
            studio.execute_checked("test", {"trigger": {}})
        with (
            patch.object(studio, "request", return_value=failure),
            patch.object(studio, "execute_checked", return_value="run"),
            patch.object(reviewer, "provision", return_value="draft"),
        ):
            verdict = reviewer.adjudicate({})
            self.assertFalse(verdict["accepted"])
            self.assertEqual(verdict["reason"], "credits_exhausted")
        studio.check_capacity(
            {
                "status": "failed",
                "errors": ["timeout"],
                "node_outputs": {"message": "credits exhausted"},
            }
        )

    def test_capacity_denial_never_publishes_case(self):
        client = app.test_client()
        headers = {"X-Tarnfield": "demo"}
        client.post("/api/start", headers=headers, json={})
        with patch.object(studio, "trial", side_effect=studio.CapacityError()):
            result = client.post(
                "/api/intake",
                json={"sample": next(iter(scenarios.STORIES))},
                headers=headers,
            )
        self.assertEqual(result.status_code, 409)
        self.assertEqual(result.json["error"], "No credits available to run the agent.")
        self.assertEqual(client.get("/api/intake").json["error"], studio.NO_CREDITS)
        other = app.test_client()
        other.post("/api/start", headers=headers, json={})
        self.assertNotIn("error", other.get("/api/intake").json)
        self.assertEqual(
            client.post("/api/start", headers=headers, json={}).json["items"], []
        )
        with self.assertRaises(studio.CapacityError):
            studio.check_capacity(
                {
                    "status": "failed",
                    "errors": ["provider status 402 Credits exhausted"],
                }
            )
        studio.check_capacity({"status": "completed", "errors": []})

    def test_withheld_answer_preserves_only_original_passages(self):
        original = "We have requested carrier confirmation."
        packet = {"sources": [{"id": "r2-email", "passages": {"@1": original}}]}
        output = {
            "explanation": "This should not appear.",
            "citations": [{"id": "r2-email", "quote": "@1"}],
        }
        checked = {"supported": False}
        self.assertEqual(
            copilot.source_excerpts(packet, output, checked),
            [{"id": "r2-email", "quote": original}],
        )
        checked["independent_review"] = {"reviews": [{"verdict": "unsafe"}]}
        self.assertEqual(copilot.source_excerpts(packet, output, checked), [])

    def test_rejected_handoff_shows_only_cited_current_task(self):
        step = "Your next step: Review the building values."
        packet = {
            "sources": [{"id": "work", "passages": {"@1": step, "@2": "Private note"}}]
        }
        draft = {
            "explanation": "You are done after handoff.",
            "citations": [{"id": "work", "quote": k} for k in ("@1", "@2")],
        }
        self.assertEqual(
            copilot.source_excerpts(packet, draft, {"supported": False}),
            [{"id": "work", "quote": step}],
        )

    def test_promised_report_is_not_completed_delivery(self):
        text = "A report will be forwarded."
        t = {
            "run_ref": "local",
            "question_input": json.dumps(
                {
                    "question": "Was the report sent?",
                    "sources": [{"id": "r1-email", "text": text}],
                }
            ),
        }
        for statement, expected in [(text, True), ("A report was forwarded.", False)]:
            out = {
                "status": "supported",
                "explanation": statement,
                "citations": [{"id": "r1-email", "quote": text}],
            }
            self.assertEqual(copilot.guard(t, out)["supported"], expected)
