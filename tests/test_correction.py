"""Exercise correction through publication with no provider calls."""

import json
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from src import checks, correction, preparer, reviewer
from src.store import ROOT


class Correction(TestCase):
    def setUp(self):
        fixture = json.loads((ROOT / "config/elmstead-recording.json").read_text())
        self.prepared = {
            "trigger": {
                "reader_input": json.dumps(fixture["packet"]),
                "checks": json.dumps(fixture["checks"]),
                "run_ref": "original",
            }
        }
        gate = checks.replay(self.prepared["trigger"], fixture["reader"])
        self.draft = fixture["preparer"]
        self.nodes = {
            "Prepare brief": {"0": [{"output": self.draft}]},
            "Check evidence": {"0": [gate]},
        }
        self.original = preparer.replay(gate, self.draft)
        assert self.original["ready"]
        self.targets = reviewer.advice_packet(self.prepared, self.original)["targets"]
        self.output = {
            "request_source": "",
            "request_excerpt": "",
            "broker_question": "",
            "findings": [
                dict(
                    self.draft["findings"][1],
                    next_step="Check the application and carrier report together.",
                )
            ],
        }
        self.gen = self.enterContext(
            patch.object(correction, "generate", return_value=self.output)
        )
        self.verify = self.enterContext(
            patch.object(reviewer, "adjudicate", side_effect=self.accept)
        )

    def accept(self, packet):
        return {
            "accepted": True,
            "execution": "second",
            "reviews": [
                {"key": t["key"], "verdict": "supported"} for t in packet["targets"]
            ],
        }

    def run_case(self, index=1, status="unsupported"):
        verdict = self.accept({"targets": self.targets})
        verdict.update(accepted=False, execution="first")
        verdict["reviews"][index].update(
            verdict=status,
            explanation="The description does not establish the requested scope.",
        )
        return correction.review_once(self.prepared, self.nodes, self.original, verdict)

    def test_correction_or_recheck_out_of_credits(self):
        from src import studio

        self.gen.side_effect = studio.CapacityError()
        original, report = self.run_case()
        self.assertFalse(report["accepted"])
        self.assertEqual(report["reason"], "credits_exhausted")
        self.assertEqual(original, self.original)
        self.verify.assert_not_called()
        self.gen.side_effect = None
        self.verify.side_effect = None
        self.verify.return_value = {
            "accepted": False,
            "reason": "credits_exhausted",
            "reviews": [],
        }
        original, report = self.run_case()
        self.assertEqual(original, self.original)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["correction"]["status"], "credits_exhausted")
        self.assertEqual(report["reason"], "credits_exhausted")
        self.verify.assert_called_once()

    def test_isolated_success(self):
        result, report = self.run_case()
        self.assertTrue(report["accepted"])
        self.assertEqual(report["correction"]["status"], "accepted")
        self.assertEqual(
            [r["key"] for r in self.gen.call_args.args[0]["repairs"]], ["finding-1"]
        )
        self.assertNotIn("targets", self.gen.call_args.args[0])
        self.assertEqual(
            [r["key"] for r in self.verify.call_args.args[0]["targets"]], ["finding-1"]
        )
        old = json.loads(self.original["handoff"])
        new = json.loads(result["handoff"])
        old["findings"][1]["next_step"] = self.output["findings"][0]["next_step"]
        self.assertEqual(old, new)

    def test_question_only_and_dependent_review(self):
        self.output.update(
            findings=[], broker_question="Could you send a complete location schedule?"
        )
        _, report = self.run_case(-1)
        self.assertTrue(report["accepted"], report)
        self.assertEqual(
            [r["key"] for r in self.verify.call_args.args[0]["targets"]], ["question"]
        )
        self.output.update(
            findings=[
                dict(
                    self.draft["findings"][0],
                    next_step="Confirm the missing location with the broker.",
                )
            ],
            broker_question="",
        )
        _, report = self.run_case(0)
        self.assertTrue(report["accepted"], report)
        self.assertEqual(
            [r["key"] for r in self.verify.call_args.args[0]["targets"]],
            ["finding-0", "question"],
        )

    def test_protect_roles_references_and_accepted_content(self):
        for field, value in [
            ("owner_role", "assistant"),
            ("issue_ids", []),
            ("source_ids", ["unknown"]),
            ("scope", "property"),
            ("suggestion", "clarify"),
            ("next_step", "Approve the quote"),
        ]:
            with (
                self.subTest(field=field),
                patch.dict(self.output["findings"][0], {field: value}),
            ):
                result, report = self.run_case()
                self.assertFalse(report["accepted"])
                self.assertEqual(result, self.original)
        for field, value in [
            ("request_excerpt", "changed"),
            ("findings", []),
            ("broker_question", "new?"),
        ]:
            with patch.dict(self.output, {field: value}):
                self.assertFalse(self.run_case()[1]["accepted"])
        self.verify.assert_not_called()

    def test_rejection_does_not_loop(self):
        self.verify.side_effect = None
        self.verify.return_value = {
            "accepted": False,
            "execution": "second",
            "reviews": [
                {
                    "key": "finding-1",
                    "verdict": "unsupported",
                    "explanation": "The scope remains unconfirmed.",
                }
            ],
        }
        result, report = self.run_case()
        self.assertFalse(report["accepted"])
        self.assertEqual(report["correction"]["status"], "withheld")
        self.assertEqual(self.original, result)
        self.verify.assert_called_once()
        self.gen.assert_called_once()

    def test_recheck_cannot_convert_verification_into_a_hold(self):
        self.verify.side_effect = None
        self.verify.return_value = {
            "accepted": False,
            "execution": "second",
            "reviews": [
                {
                    "key": "finding-1",
                    "verdict": "unsafe",
                    "explanation": "A proposed hold requires a human decision.",
                }
            ],
        }
        result, report = self.run_case()
        self.assertEqual(result, self.original)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["correction"]["status"], "withheld")
        self.assertEqual(report["correction"]["recheck"], self.verify.return_value)
        self.gen.assert_called_once()
        self.verify.assert_called_once()

    def test_fail_closed(self):
        self.assertFalse(self.run_case(status="unsafe")[1]["accepted"])
        self.gen.assert_not_called()
        self.gen.side_effect = TimeoutError()
        self.assertFalse(self.run_case()[1]["accepted"])
        self.gen.assert_called_once()
        self.verify.assert_not_called()

    def test_verify_correction_origin(self):
        t = {"run_ref": "a", "correction_input": "input"}
        r = {
            "execution_id": "run",
            "status": "success",
            "node_outputs": {
                "Submission": {"0": [t]},
                "Read evidence": {
                    "0": [dict(t, status="completed", output=self.output)]
                },
            },
        }
        self.assertEqual(correction.verify(t, "run", r), self.output)
        other = deepcopy(r)
        other["node_outputs"]["Read evidence"]["0"][0]["run_ref"] = "other"
        with self.assertRaises(ValueError):
            correction.verify(t, "run", other)
