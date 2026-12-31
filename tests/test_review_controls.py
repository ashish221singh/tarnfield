"""Regression cases from the pre-release review. Never execute Studio."""

import json
from copy import deepcopy
from datetime import UTC, datetime
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from pypdf import PdfReader
from werkzeug.datastructures import FileStorage, MultiDict

from src import (
    checks,
    copilot,
    desk,
    evidence,
    intake,
    preparer,
    reviewer,
    rules,
    scenarios,
    uploads,
)
from src.app import app
from src.store import Store, connect, initialize
from src.workflow import Workflow, rationale
from tests.test_workflow import attestation


class ControlTests(TestCase):
    def test_split_requires_current_broker_instruction(self):
        def match(*texts):
            return intake.split_instruction(
                [{"body": body, "revision": i} for i, body in enumerate(texts, 1)]
            )

        yes = "You may review each line separately."
        no = "Please quote both lines together."
        self.assertEqual(match(no, yes), {"email": "r2-email", "excerpt": yes})
        self.assertEqual(
            match(yes, "Attached is the updated claims report.")["email"], "r1-email"
        )
        for text in [
            no,
            "Please do not review both lines separately.",
            "Can you consider both lines?",
            "Separate handling is not permitted.",
            "We need a single package.",
            "If approved, you may review each line separately.",
            yes + " " + no,
        ]:
            self.assertIsNone(match(text))
        for text in [
            no,
            "I withdraw permission.",
            "Please disregard my last message.",
            "The lines must stay together.",
            "We no longer agree.",
        ]:
            self.assertIsNone(match(yes, text))
        with connect() as db, db.transaction(force_rollback=True):
            initialize(db)
            store = Store(db, "consent-" + uuid4().hex)
            case, rev = store.ingest(scenarios.original("NCP-215"))
            w = Workflow(store, case)
            token = w.view(rev)["snapshot"]
            with self.assertRaisesRegex(ValueError, "instruction"):
                w.approve_split(
                    token, "morgan", "r1-email", no, "Eligible for separate decisions"
                )
            self.assertIsNone(w.view(rev)["split"])

    def test_installer_answers_are_source_linked(self):
        for sentence, party in [
            ("Customers sign directly with the installer.", "customer"),
            ("The customer signs the installation contract.", "customer"),
            ("The applicant signs the installation contract.", "subcontract"),
            ("The installation contract was signed by the insured.", "subcontract"),
            ("The customer might sign the installation contract.", None),
            ("The customer has not signed the installation contract.", None),
            ("The customer signs the installation contract?", None),
            ("Customers sign directly with the finance company.", None),
            ("The applicant signs the financing contract.", None),
        ]:
            self.assertEqual(intake.installer_party(sentence), party, sentence)
            excerpts = {}
            snap = {"messages": [{}, {"revision": 2, "files": [], "body": sentence}]}
            intake.candidates(snap, {"installer": {"asked": 1}}, excerpts=excerpts)
            self.assertEqual(
                excerpts, {"installer": {"r2-email": [sentence]}} if party else {}
            )

    def test_rationale(self):
        for text in [
            "x",
            "asdsadsa",
            "OK",
            "---",
            "looks good",
            "test test",
            "n/a",
            "placeholder",
        ]:
            with self.assertRaises(ValueError):
                rationale(text)
        self.assertEqual(rationale("Exceeds G2."), "Exceeds G2.")

    def test_completed_inspections_and_reopening(self):
        history = []
        inspections = []
        for total, done in [(0, 0), (1, 0), (1, 1), (2, 1), (2, 2)]:
            history = [{"kind": "decision", "sequence": k} for k in range(total)]
            inspections = [{"decision": k} for k in range(done)]
            status = desk.inspection_status(history, inspections)
            self.assertEqual(len(status["pending"]), total - done)
            file = {"todo": {}, "state": {}, "inspectionStatus": status}
            result = copilot._next_step(file, "alex")
            self.assertEqual("no decision" in result.lower(), total == 0)
            self.assertEqual(
                "Inspection complete" in result, total == done and total > 0
            )

    def test_same_evidence_across_the_eastern_guide_boundary(self):
        sample = scenarios.library()[1]
        files = evidence.read_mail(scenarios.original(sample["id"]))["attachments"]
        form = MultiDict(
            {
                "applicant": sample["name"],
                "body": sample["message"],
                "email": "contact@agency.example",
                "consent": "test",
            }
        )
        with connect() as db, db.transaction(force_rollback=True):
            initialize(db)
            store = Store(db, "calendar-" + uuid4().hex)
            cases = []
            for hour, version in [(4, "v4"), (5, "v5")]:
                form["email"] = f"contact{hour}@agency.example"
                stamp = datetime(2027, 1, 1, hour, tzinfo=UTC)
                docs = MultiDict(
                    [
                        ("documents", FileStorage(stream=BytesIO(data), filename=name))
                        for name, data in files
                    ]
                )
                with patch("src.uploads.datetime") as clock:
                    clock.now.return_value = stamp
                    _, raw, indexed = uploads.unpack(form, docs)
                case, rev = store.ingest(raw, indexed=indexed)
                cases.append((case, rev, version))
            for case, rev, version in cases:
                self.assertEqual(
                    store.snapshot(case, rev)["upload"]["mode"], "structured"
                )
                trigger = checks.prepare(store, case, rev)["trigger"]
                self.assertEqual(json.loads(trigger["checks"])["guide"], version)
                w = Workflow(store, case)
                token = w.view(rev)["snapshot"]
                facts, sources = attestation(store, case, rev)
                w.review(
                    token,
                    "sarah",
                    facts,
                    sources,
                    "Checked original application and schedule",
                )
                seq = w.decide(
                    w.view(rev)["snapshot"],
                    "morgan",
                    "package",
                    "quote",
                    "Values within authority and claims checked.",
                    manual_reason="Reviewed the original exhibits.",
                )
                self.assertEqual(w.audit("alex", seq)["guide"], rules.GUIDES[version])
        self.assertIsNone(rules.at_receipt(datetime(2027, 4, 1, 5, tzinfo=UTC)))

    def test_versioned_pdf(self):
        with app.test_client() as client:
            for version, policy in rules.GUIDES.items():
                with client.get("/guide?version=" + version) as res:
                    pdf = PdfReader(BytesIO(res.data))
                    text = " ".join(
                        " ".join(p.extract_text().split()) for p in pdf.pages
                    )
                    self.assertIn("Guide " + version, text)
                    for rule in policy["rules"].values():
                        self.assertIn(rule, text)
            self.assertEqual(client.get("/guide?version=unknown").status_code, 404)

    def test_reader_and_preparer_reject_invented_premises(self):
        sample = json.loads((rules.ROOT / "config/elmstead-recording.json").read_text())
        trigger = {
            "run_ref": "local",
            "reader_input": json.dumps(sample["packet"]),
            "checks": json.dumps(sample["checks"]),
        }
        gate = checks.replay(trigger, sample["reader"])
        self.assertTrue(preparer.replay(gate, sample["preparer"])["ready"])
        reader = deepcopy(sample["reader"])
        next(o for o in reader["observations"] if o["field"] == "coverage request")[
            "value"
        ] += " plus cyber liability"
        self.assertFalse(checks.replay(trigger, reader)["can_prepare"])
        for reason in [
            "The insured has already signed a contract for installation.",
            "The submission is for buildings located in Alaska.",
        ]:
            advice = deepcopy(sample["preparer"])
            advice["findings"][0]["reason"] = reason
            self.assertFalse(preparer.replay(gate, advice)["ready"])

    def test_copilot_location_and_signer(self):
        for source, claim, want in [
            ("The warehouse is in Ohio.", "The warehouse is in Indiana.", False),
            ("The warehouse is in Ohio.", "The warehouse is located in Ohio.", True),
            (
                "The customer signed the installation contract.",
                "The insured signed the installation contract.",
                False,
            ),
            (
                "The customer signed the installation contract.",
                "The customer signed the installation agreement.",
                True,
            ),
            (
                "The customer has not signed the contract.",
                "The customer signed the contract.",
                False,
            ),
        ]:
            packet = {
                "question": "What is confirmed?",
                "sources": [{"id": "r1-a1-p1", "title": "Application", "text": source}],
            }
            output = {
                "status": "supported",
                "explanation": claim,
                "citations": [{"id": "r1-a1-p1", "quote": source}],
            }
            guarded = copilot.guard(
                {"run_ref": "example", "question_input": json.dumps(packet)}, output
            )
            self.assertEqual(guarded["supported"], want, (claim, guarded))

    def test_verdict_must_bind_to_answer_not_citation(self):
        source = "The warehouse is in Ohio."
        claim = "The warehouse is in Indiana."
        packet = {"question": "Where?", "sources": [{"id": "r1", "text": source}]}
        candidate = {
            "supported": True,
            "answer": {
                "explanation": claim,
                "citations": [{"id": "r1", "quote": source}],
            },
        }

        def evaluate(packet):
            trigger = {"run_ref": "review", "review_input": json.dumps(packet)}
            row = {
                "key": "answer",
                "verdict": "contradicted",
                "clause": clause,
                "explanation": "The page identifies Ohio.",
                "source_id": "r1",
            }
            node = {**trigger, "status": "completed", "output": {"reviews": [row]}}
            return reviewer.verify(
                trigger,
                "review",
                {
                    "execution_id": "review",
                    "status": "success",
                    "node_outputs": {
                        "Submission": {"0": [trigger]},
                        "Read evidence": {"0": [node]},
                    },
                },
            )

        with patch.object(reviewer, "evaluate", side_effect=evaluate):
            for clause, reason in [
                (claim, "unsupported_meaning"),
                (source, "review_unavailable"),
            ]:
                result = reviewer.answer(packet, candidate)
                self.assertFalse(result["supported"])
                self.assertEqual(result["answer"], "")
                self.assertEqual(result["reason"], reason)
