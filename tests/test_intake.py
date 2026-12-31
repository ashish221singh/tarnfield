"""Exercise live-intake routes and verification with Studio transport replaced."""

import json
from unittest import TestCase
from unittest.mock import patch

from src import preparer, studio
from src.app import app
from src.store import ROOT
from tests.test_checks import execution, synthetic_read

HEADERS = {"X-Tarnfield": "demo"}
SAMPLE = "RWB-841"
FILE = "/api/files/" + SAMPLE


def extended_reader(trigger, sample):
    """Keep the captured v4 observations and add a controlled read of the new exhibit."""
    extra = synthetic_read(trigger)
    old = sample["reader"]
    seen = {s["source_id"] for s in old["sources"]}
    return {
        **old,
        "sources": extra["sources"],
        "observations": old["observations"]
        + [
            o for o in extra["observations"] if not set(o["source_refs"]).issubset(seen)
        ],
    }


class Intake(TestCase):
    def setUp(self):
        self.review = self.enterContext(
            patch(
                "src.reviewer.evaluate",
                return_value={"accepted": True, "execution": "fixture"},
            )
        )
        self.enterContext(
            patch.dict(
                app.config,
                TESTING=True,
                SEEDED_DEMO=False,
                LIVE_QUESTIONS=False,
                LIVE_REPLIES=False,
            )
        )
        self.enterContext(
            patch.object(
                studio,
                "provision",
                return_value=("saved", preparer.graph("reader", "preparer")),
            )
        )
        self.api = self.enterContext(
            patch.object(
                studio, "request", side_effect=AssertionError("Unexpected run")
            )
        )
        self.client = app.test_client()

    def post(self, path="/api/start", status=200, **payload):
        response = self.client.post(path, json=payload, headers=HEADERS)
        self.assertEqual(response.status_code, status, response.json)
        return response.json

    def assert_empty(self):
        queue = self.post()
        self.assertEqual(queue["items"], [])
        self.assertIsNone(queue["intake"])
        self.assertIsNone(self.client.get("/api/intake").json["intake"])
        self.assertEqual(self.client.get(FILE).status_code, 404)
        return queue

    def test_catalogue_is_separate_from_queue(self):
        queue = self.assert_empty()
        self.assertEqual(queue["actor"], "sarah")
        library = queue["library"]
        self.assertEqual(len(library), 12)
        self.assertEqual(
            {s["id"] for s in library},
            {p.parent.name for p in (ROOT / "samples-v5").glob("*/broker.eml")},
        )
        for sample in library:
            for key in (
                "name",
                "contact",
                "message",
                "files",
                "topic",
                "summary",
                "path",
            ):
                self.assertTrue(sample[key], (sample["id"], key))
            self.assertEqual(
                self.client.get("/api/files/" + sample["id"]).status_code, 404
            )
        self.api.assert_not_called()

    def test_old_seeded_session_starts_fresh(self):
        with patch.dict(app.config, SEEDED_DEMO=True):
            self.assertEqual(len(self.post(actor="morgan")["items"]), 12)
            self.post("/api/intake", 409, sample=SAMPLE)
        with self.client.session_transaction() as session:
            old = session["ws"]
            del session["mode"]  # Old signed cookies predate the mode flag.
        self.assertEqual(self.assert_empty()["actor"], "sarah")
        with self.client.session_transaction() as session:
            self.assertNotEqual(session["ws"], old)
        self.api.assert_not_called()

    def test_only_catalogued_samples_can_run(self):
        self.post("/api/intake", 401, sample=SAMPLE)
        self.post()
        for sample in (None, [], "../RWB-841", "Unknown"):
            self.post("/api/intake", 409, sample=sample)
        self.assert_empty()
        self.api.assert_not_called()

    def studio_run(self, outcome, inspect_pending=None):
        """Only emulate HTTP responses. Exercise the real trial, checks and store."""

        def transport(path, body=None):
            if path == "/api/workflows/saved":
                return {"flow_data": preparer.graph("reader", "preparer")}
            if path == "/api/workflows/execute":
                self.assertEqual(body["environment"], "test")
                self.assertEqual(body["workflow_id"], "saved")
                self.assertEqual(
                    self.client.get("/api/intake").json["intake"]["stage"], "prepare"
                )
                (transport.trigger,) = body["input"]
                return {"execution_id": "run"}
            self.assertEqual(path, "/api/executions/run")
            if inspect_pending:
                inspect_pending()
            if outcome == "network":
                raise TimeoutError("Studio unavailable")
            if outcome == "failed":
                return {"status": "failed", "execution_id": "run"}
            if outcome == "mismatch":
                return {"status": "success", "execution_id": "wrong"}
            if outcome == "reader_rejected":
                return execution(transport.trigger, {})
            sample = json.loads((ROOT / "config/elmstead-recording.json").read_text())
            trigger = transport.trigger
            self.assertEqual(
                json.loads(trigger["reader_input"])["subject"],
                sample["packet"]["subject"],
            )
            run = execution(trigger, extended_reader(trigger, sample))
            nodes = run["node_outputs"]
            gate = nodes.pop("Ready for preparation")["0"][0]
            advice = sample["preparer"]
            if outcome == "withhold":
                advice["request_excerpt"] = "Invented broker request."
            checked = preparer.replay(gate, advice)
            self.assertEqual(checked["ready"], outcome == "ready")
            nodes["Prepare brief"] = {
                "0": [gate | {"status": "completed", "output": advice}]
            }
            nodes["Check recommendations"] = {"0": [checked]}
            if checked["ready"]:
                nodes["Ready for human review"] = {"0": [checked], "1": []}
                nodes["Human review"] = {"0": [checked]}
            else:
                nodes["Ready for human review"] = {"0": [], "1": [checked]}
                nodes["Withhold recommendations"] = {"0": [checked]}
            return run

        self.api.side_effect = transport

    def test_verified_run_progress_publication_duplicate_and_reset(self):
        self.post()
        other = app.test_client()
        other.post("/api/start", json={}, headers=HEADERS)

        def inspect_pending():
            self.assertEqual(
                self.client.get("/api/intake").json["intake"],
                {"id": SAMPLE, "stage": "running"},
            )
            self.assertIsNone(other.get("/api/intake").json["intake"])
            refresh = self.post()
            self.assertEqual(refresh["intake"], {"id": SAMPLE, "stage": "running"})
            self.assertEqual(refresh["items"], [])
            self.assertEqual(self.client.get(FILE).status_code, 404)
            self.post("/api/start", 409, fresh=True)
            self.post("/api/intake", 409, sample=SAMPLE)

        self.studio_run("ready", inspect_pending)
        self.assertEqual(
            self.post("/api/intake", sample=SAMPLE), {"id": SAMPLE, "ready": True}
        )
        queue = self.post(actor="morgan")
        self.assertIsNone(queue["intake"])
        self.assertEqual([item["id"] for item in queue["items"]], [SAMPLE])
        self.assertEqual(other.get(FILE).status_code, 404)
        case = self.client.get(FILE).json
        details = case["state"]["recommendation"]["details"]
        self.assertEqual(details["execution_id"], "run")
        self.assertFalse(details.get("replay"))
        self.assertTrue(details["handoff"]["findings"])
        self.assertFalse(case["state"]["decisions"])
        self.api.reset_mock()
        self.post("/api/intake", 409, sample=SAMPLE)
        self.assertEqual(self.post(fresh=True)["actor"], "sarah")
        self.assert_empty()
        self.api.assert_not_called()

    def test_verified_withholding_publishes_manual_case_without_replay(self):
        self.post()
        self.studio_run("withhold")
        self.assertEqual(
            self.post("/api/intake", sample=SAMPLE), {"id": SAMPLE, "ready": False}
        )
        (item,) = self.post()["items"]
        self.assertTrue(item["manual"])
        details = self.client.get(FILE).json["state"]["recommendation"]["details"]
        self.assertEqual(details["execution_id"], "run")
        self.assertEqual(details["reason"], "unsupported_request")
        self.assertFalse(details.get("replay"))
        self.assertIsNone(details["handoff"])

    def test_reader_withheld_on_second_sample_preserves_first_case(self):
        self.post()
        self.studio_run("ready")
        self.post("/api/intake", sample=SAMPLE)
        self.studio_run("reader_rejected")
        self.assertFalse(self.post("/api/intake", sample="ME-112")["ready"])
        queue = self.post()
        self.assertEqual(
            {item["id"]: item["manual"] for item in queue["items"]},
            {SAMPLE: False, "ME-112": True},
        )

    def test_unrecorded_result_cannot_publish(self):
        self.post()
        with patch.object(
            studio, "trial", return_value={"ready": True, "reason": "ok"}
        ):
            self.post("/api/intake", 409, sample=SAMPLE)
        self.assert_empty()

    def test_failures_leave_no_case_and_release_lock_for_retry(self):
        self.post()
        for outcome in ("failed", "network", "mismatch"):
            with self.subTest(outcome=outcome):
                self.studio_run(outcome)
                error = self.post("/api/intake", 409, sample=SAMPLE)["error"]
                self.assertIn("No case was added", error)
                self.assert_empty()
        self.studio_run("ready")
        self.assertTrue(self.post("/api/intake", sample=SAMPLE)["ready"])

    def test_exhausted_reviewer_leaves_manual_evidence_only(self):
        self.post()
        self.studio_run("ready")
        self.review.side_effect = studio.CapacityError()
        self.assertFalse(self.post("/api/intake", sample=SAMPLE)["ready"])
        details = self.client.get(FILE).json["state"]["recommendation"]["details"]
        self.assertEqual(details["reason"], "credits_exhausted")
        self.assertIsNone(details["handoff"])
        self.assertTrue(self.post()["items"][0]["credits_exhausted"])
        self.review.assert_called_once()

    def test_independent_review_blocks_unsupported_handoff(self):
        self.post()
        self.studio_run("ready")
        self.review.return_value = {
            "accepted": False,
            "execution": "veto",
            "reviews": [{"key": "finding-0", "verdict": "unsupported"}],
        }
        self.assertFalse(self.post("/api/intake", sample=SAMPLE)["ready"])
        details = self.client.get(FILE).json["state"]["recommendation"]["details"]
        self.assertEqual(details["reason"], "unsupported_meaning")
        self.assertIsNone(details["handoff"])
        self.assertIsNone(details["reader_output"])
        self.assertEqual(details["independent_review"]["execution"], "veto")

    def test_supported_evidence_does_not_confer_decision_authority(self):
        for key, verdict, expected in [
            ("finding-1", "unsupported", 3),
            ("finding-1", "unsafe", 0),
            ("finding-1", "contradicted", 0),
            ("finding-0", "unsupported", 0),
            ("finding-3", "unsupported", 0),
            ("question", "unsupported", 0),
        ]:
            with self.subTest(key=key, verdict=verdict):
                self.post(fresh=True)
                self.studio_run("ready")
                self.review.return_value = {
                    "accepted": False,
                    "execution": "review",
                    "reviews": [
                        {"key": k, "verdict": verdict if k == key else "supported"}
                        for k in (
                            "finding-0",
                            "finding-1",
                            "finding-2",
                            "finding-3",
                            "question",
                        )
                    ],
                }
                self.assertFalse(self.post("/api/intake", sample=SAMPLE)["ready"])
                item = self.post()["items"][0]
                self.assertTrue(item["manual"])
                self.assertEqual(item["partial_analysis"], bool(expected))
                details = self.client.get(FILE).json["state"]["recommendation"][
                    "details"
                ]
                self.assertIsNone(details["handoff"])
                self.assertIsNone(details["reader_output"])
                self.assertEqual(bool(details["manual_checks"]), bool(expected))
                found = details["supported_findings"]
                self.assertEqual(len(found), expected)
                if expected:
                    self.assertEqual(
                        [f["suggestion"] for f in found],
                        ["clarify", "track_reply", "withhold"],
                    )

    def test_only_rechecked_finding_can_enter_decision_brief(self):
        self.post()
        self.studio_run("ready")
        captured = []

        def inspect(packet):
            keys = [t["key"] for t in packet["targets"]]
            captured.append(keys)
            rows = [
                {
                    "key": k,
                    "verdict": "supported",
                    "clause": "",
                    "source_id": "",
                    "explanation": "",
                }
                for k in keys
            ]
            if len(captured) == 1:
                rows[1].update(
                    verdict="unsupported",
                    clause=packet["targets"][1]["statement"]["reason"],
                    explanation="Check the original loss record.",
                )
            return {
                "execution": "review-" + str(len(captured)),
                "reviews": rows,
                "accepted": len(captured) == 2,
            }

        self.review.side_effect = inspect

        def correct(packet, trace):
            self.assertEqual([r["key"] for r in packet["repairs"]], ["finding-1"])
            finding = packet["repairs"][0]["statement"].copy()
            finding.pop("rule_ids")
            finding["next_step"] = (
                "Check the carrier report and the original application together."
            )
            return {
                "request_source": "",
                "request_excerpt": "",
                "broker_question": "",
                "findings": [finding],
            }

        with patch("src.correction.generate", side_effect=correct) as gen:
            self.assertTrue(self.post("/api/intake", sample=SAMPLE)["ready"])
            gen.assert_called_once()
        self.assertEqual(
            captured,
            [
                ["finding-0", "finding-1", "finding-2", "finding-3", "question"],
                ["finding-1"],
            ],
        )
        result = self.client.get(FILE).json["state"]["recommendation"]["details"]
        self.assertEqual(
            result["independent_review"]["correction"]["status"], "accepted"
        )
        self.assertIn(
            "original application together",
            result["handoff"]["findings"][1]["next_step"],
        )
