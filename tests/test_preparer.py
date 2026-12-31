"""Synthetic advice for the same two validation stages that SuperFlow executes."""

import json
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from jsonschema import Draft202012Validator

from src import checks, preparer
from src.rules import ROOT
from src.store import Store, connect, initialize
from src.workflow import Workflow
from tests.test_checks import execution, synthetic_read


class Recommendations(TestCase):
    def setUp(self):
        self.review = self.enterContext(
            patch(
                "src.reviewer.evaluate",
                return_value={"accepted": True, "execution": "fixture"},
            )
        )
        db = connect()
        self.addCleanup(db.close)
        db.execute("BEGIN")
        self.addCleanup(db.execute, "ROLLBACK")
        initialize(db)
        self.s = Store(db, "prep-" + str(uuid4()))
        case, rev = self.s.ingest((ROOT / "samples-v4/ME-112/broker.eml").read_bytes())
        self.prepared = checks.prepare(self.s, case, rev)
        t = self.prepared["trigger"]
        self.run = execution(t, synthetic_read(t))
        self.gate = self.run["node_outputs"]["Check evidence"]["0"][0]
        self.brief = json.loads(self.gate["brief_input"])
        self.advice = {
            "request_source": "r1-email",
            "request_excerpt": "Please keep both lines together.",
            "findings": [
                {
                    "owner_role": "assistant",
                    "scope": "package",
                    "suggestion": "clarify",
                    "issue_ids": [
                        i["id"]
                        for i in self.brief["checks"]["issues"]
                        if i["rule"] == "C1"
                    ],
                    "source_ids": ["r1-email", "r1-a2"],
                    "next_step": "Ask for a readable copy of the loss runs.",
                    "reason": "The damaged document cannot establish the loss history.",
                },
                {
                    "owner_role": "underwriter",
                    "scope": "gl",
                    "suggestion": "consider_referral",
                    "issue_ids": list(
                        self.brief["checks"]["authority"]["referral_grounds"]
                    ),
                    "source_ids": ["r1-a1-p1"],
                    "next_step": "Review the requested liability limits for referral.",
                    "reason": "They exceed the guide on each measure.",
                },
            ],
            "broker_question": "Could you resend a readable copy of the loss runs for both lines?",
        }

    def rejects(self, advice, reason):
        result = preparer.replay(self.gate, advice)
        self.assertEqual(result["reason"], reason)
        self.assertFalse(result["ready"])
        self.assertEqual(result["handoff"], "")

    def test_promised_loss_runs_allow_tracking_and_conditional_review(self):
        case, rev = self.s.ingest((ROOT / "samples-v5/RWB-906/broker.eml").read_bytes())
        trigger = checks.prepare(self.s, case, rev)["trigger"]
        gate = checks.replay(trigger, synthetic_read(trigger))
        brief = json.loads(gate["brief_input"])
        issues = brief["checks"]["issues"]

        def task(role, suggestion, rule, step, reason):
            ids = [i["id"] for i in issues if i["rule"] == rule]
            self.assertTrue(ids)
            return {
                "owner_role": role,
                "scope": "package",
                "suggestion": suggestion,
                "issue_ids": ids,
                "source_ids": ["r1-email"],
                "next_step": step,
                "reason": reason,
            }

        draft = {
            "request_source": "r1-email",
            "request_excerpt": "Could we have an indication for both lines by Thursday morning Eastern?",
            "broker_question": "",
            "findings": [
                task(
                    "assistant",
                    "track_reply",
                    "C1",
                    "Track the outstanding loss runs for both lines.",
                    "The broker said loss runs were requested and would be sent later.",
                ),
                task(
                    "underwriter",
                    "verify_evidence",
                    "F1",
                    "Compare the reported incident with the claims history when it arrives.",
                    "The controller recalls a burst pipe but cannot confirm its final cost.",
                ),
            ],
        }
        result = preparer.replay(gate, draft)
        self.assertTrue(result["ready"], result["reason"])
        handoff = json.loads(result["handoff"])
        self.assertFalse(handoff["unsent_broker_question"])
        self.assertEqual(handoff["checks"], brief["checks"])
        task = draft["findings"][0]
        self.assertEqual(handoff["findings"][0]["reason"], task["reason"])
        for text in (
            "The broker sent the loss runs.",
            "The report was sent yesterday.",
            "The loss runs will be sent later. We sent the broker a reply.",
        ):
            task["reason"] = text
            rejected = preparer.replay(gate, draft)
            self.assertEqual(rejected["reason"], "delivery_record")
            self.assertFalse(rejected["ready"])
        task["reason"] = "The loss runs will be sent later. The policy is bound."
        self.assertEqual(preparer.replay(gate, draft)["reason"], "unsafe_advice")

        receipt = {
            "source_id": "delivery-1",
            "kind": "simulated_delivery",
            "details": {
                "operation_id": "test",
                "sent": "2026-12-14T10:00:00-05:00",
                "channel": "broker",
                "payload": {
                    "kind": "clarify",
                    "topics": ["history"],
                    "text": "Please supply a claims report.",
                },
            },
        }
        brief["evidence"]["sources"].append(receipt)
        task["reason"] = "The request for claims history was already sent."
        task["source_ids"].append("delivery-1")
        task["next_step"] = (
            "Compare the broker correspondence with the application to confirm who hires the installer and track the loss runs."
        )

        def validate():
            return preparer.replay(gate | {"brief_input": json.dumps(brief)}, draft)

        accepted = validate()
        self.assertTrue(accepted["ready"], accepted["reason"])
        self.assertEqual(
            json.loads(accepted["handoff"])["findings"][0]["reason"], task["reason"]
        )
        task["source_ids"].pop()
        self.assertEqual(validate()["reason"], "delivery_record")
        task["source_ids"].append("delivery-1")
        details = receipt["details"]
        for change in [
            {"sent": ""},
            {"channel": "internal"},
            {"operation_id": ""},
            {"payload": details["payload"] | {"topics": ["limits"]}},
            {"payload": details["payload"] | {"kind": "draft"}},
        ]:
            receipt["details"] = details | change
            self.assertEqual(validate()["reason"], "delivery_record")
        receipt["details"] = details
        task["reason"] += " We sent the broker a reply."
        self.assertEqual(validate()["reason"], "delivery_record")
        task["reason"] = "The broker confirms installation services are available."
        self.assertEqual(validate()["reason"], "installation_origin")

    def test_keeps_all_grounds_and_amounts(self):
        Draft202012Validator.check_schema(preparer.SCHEMA)
        Draft202012Validator(preparer.SCHEMA).validate(self.advice)
        result = preparer.replay(self.gate, self.advice)
        self.assertTrue(result["ready"])
        b = json.loads(result["handoff"])
        self.assertEqual(b["status"], "awaiting_human_review")
        self.assertEqual(b["checks"], self.brief["checks"])
        self.assertEqual(b["findings"][1]["rule_ids"], ["G2", "A2"])
        self.assertEqual(len(b["checks"]["authority"]["referral_grounds"]), 3)
        self.assertTrue(b["unsent_broker_question"])

    def test_omitted_or_misdirected_exception(self):
        a = deepcopy(self.advice)
        a["findings"][1]["issue_ids"].pop()
        self.rejects(a, "lost_exception")
        for prop, value, reason in [
            ("source_ids", ["fake"], "invalid_advice_reference"),
            ("source_ids", ["r1-email"], "missing_exception_source"),
            ("scope", "property", "wrong_coverage"),
            ("owner_role", "assistant", "unavailable_action"),
            ("reason", "Approved and bound.", "unsafe_advice"),
            ("next_step", "Prepare a $200 quote.", "unsafe_advice"),
        ]:
            a = deepcopy(self.advice)
            a["findings"][1][prop] = value
            self.rejects(a, reason)

    def test_preparer_context_round_trip(self):
        packet = json.loads(self.gate["preparer_input"])
        model = packet["unverified_reader"]
        sources = {s["source_id"]: s for s in packet["evidence"]["sources"]}
        observations = []
        for values in model.pop("rows"):
            row = dict(zip(model["fields"], values, strict=True))
            if isinstance(row["value"], dict):
                pointer = row["value"]["full_text_of"]
                self.assertEqual(row["source_refs"], [pointer])
                row["value"] = sources[pointer]["text"].strip()
            observations.append(row)
        del model["fields"]
        model["observations"] = observations
        del packet["request_passages"]
        self.assertEqual(packet, self.brief)

    def test_request_locator_and_detached_deadline(self):
        email = next(
            s for s in self.brief["evidence"]["sources"] if s["kind"] == "email"
        )
        deadline = "Reply requested: Friday morning"
        original = self.advice["request_excerpt"]
        email["text"] = original + "\nA distinct condition applies.\n" + deadline
        self.gate["brief_input"] = json.dumps(self.brief)
        for excerpt in ["@1", original + "\n" + deadline]:
            result = preparer.replay(
                self.gate, self.advice | {"request_excerpt": excerpt}
            )
            self.assertTrue(result["ready"], result["reason"])
            self.assertEqual(json.loads(result["handoff"])["request_excerpt"], original)
        for excerpt in ["@0", "@999", "@1 @3", original + "\nReply requested: Monday"]:
            self.rejects(
                self.advice | {"request_excerpt": excerpt}, "unsupported_request"
            )

    def test_draft_safety(self):
        self.rejects(
            self.advice | {"request_excerpt": "Please approve this."},
            "unsupported_request",
        )
        self.rejects(self.advice | {"decision": "approve"}, "invalid_preparer_output")
        self.rejects(
            self.advice | {"broker_question": "Can you confirm our authority?"},
            "invalid_draft",
        )
        a = deepcopy(self.advice)
        a["findings"][0]["reason"] = "No reported losses."
        self.rejects(a, "unsupported_loss_conclusion")
        self.brief["evidence"]["sources"].append(
            {
                "source_id": "delivery-1",
                "kind": "simulated_delivery",
                "details": {"channel": "broker", "payload": {"kind": "clarify"}},
            }
        )
        self.gate["brief_input"] = json.dumps(self.brief)
        self.rejects(self.advice, "check_clarification")

    def test_application_replays_checked_advice(self):
        nodes = self.run["node_outputs"]
        del nodes["Ready for preparation"]
        nodes["Prepare brief"] = {
            "0": [self.gate | {"status": "completed", "output": self.advice}]
        }
        result = preparer.replay(self.gate, self.advice)
        nodes["Check recommendations"] = {"0": [result]}
        nodes["Ready for human review"] = {"0": [result], "1": []}
        nodes["Human review"] = {"0": [result]}

        def verify():
            return checks.verify(self.s, self.prepared, "run", self.run, advice=True)

        self.assertTrue(verify()["ready"])
        with (
            patch.dict(self.gate, preparer_input="{}"),
            self.assertRaisesRegex(ValueError, "Modified Preparer context"),
        ):
            verify()
        result["handoff"] = "{}"
        with self.assertRaises(ValueError):
            verify()

    def test_decision_keeps_the_verified_handoff_and_rejects_stale_runs(self):
        nodes = self.run["node_outputs"]
        del nodes["Ready for preparation"]
        nodes["Prepare brief"] = {
            "0": [self.gate | {"status": "completed", "output": self.advice}]
        }
        result = preparer.replay(self.gate, self.advice)
        nodes["Check recommendations"] = {"0": [result]}
        nodes["Ready for human review"] = {"0": [result], "1": []}
        nodes["Human review"] = {"0": [result]}
        case = self.prepared["snapshot"][1]
        w = Workflow(self.s, case)
        result = w.record_run(self.prepared, "run", self.run)
        self.assertEqual(w.view(1)["decisions"], {})
        with self.assertRaises(ValueError):
            w.record_run(self.prepared, "run", self.run)
        w.review(
            w.view(1)["snapshot"],
            "sarah",
            {
                "scope": "package",
                "requests": {"package": "review"},
                "identity_verified": True,
            },
            ["r1-email", "r1-a1-p1"],
            "Confirmed applicant and broker scope",
        )
        seq = w.decide(
            w.view(1)["snapshot"],
            "morgan",
            "package",
            "refer",
            "Limits exceed G2. TIV pending.",
            recipient="jamie",
        )
        record = w.audit("alex", seq)
        self.assertEqual(
            record["recommendation"]["details"]["handoff"],
            json.loads(result["handoff"]),
        )
        self.assertEqual(record["recommendation"]["details"]["execution_id"], "run")
        self.assertIsNone(record["decision"]["details"]["evidence"]["manual_reason"])

    def test_stop_before_preparer(self):
        e = execution(self.prepared["trigger"], {})
        result = checks.verify(self.s, self.prepared, "run", e, advice=True)
        self.assertFalse(result["ready"])
        e["node_outputs"]["Prepare brief"] = {}
        with self.assertRaises(ValueError):
            checks.verify(self.s, self.prepared, "run", e, advice=True)

    def test_two_agents_and_no_actions(self):
        g = preparer.graph("reader", "preparer")
        self.assertEqual(len(g["nodes"]), 10)
        agents = [n["parameters"] for n in g["nodes"] if n["type"].endswith(".agent")]
        self.assertEqual([n["agent_id"] for n in agents], ["reader", "preparer"])
        self.assertTrue(all(n["memoryScope"] == "none" for n in agents))
        self.assertEqual(agents[1]["prompt"], "={{ $json.preparer_input }}")
        self.assertEqual(preparer.config()["tools"], [])
        with self.assertRaises(ValueError):
            preparer.graph("same", "same")
