"""Exercise multipart intake with real file parsers and no Studio traffic."""

import json
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from openpyxl import Workbook
from reportlab.pdfgen.canvas import Canvas
from werkzeug.datastructures import MultiDict

from src import checks, copilot, scenarios, studio, uploads
from src.app import app
from src.evidence import read_mail
from src.workflow import Workflow
from tests.test_checks import synthetic_read

HEADERS = {"X-Tarnfield": "demo"}


def pdf():
    p = BytesIO()
    c = Canvas(p)
    c.drawString(32, 730, "Pine Bakery / Bakery and retail counter in a leased unit.")
    c.save()
    return p.getvalue()


def workbook(formula=False):
    b = BytesIO()
    w = Workbook()
    w.active.append(["Equipment", "Value USD"])
    w.active.append(["Oven", "=1+2" if formula else 9400])
    w.save(b)
    return b.getvalue()


class UploadTests(TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(app.config, TESTING=True, SEEDED_DEMO=False, LIVE_REPLIES=False)
        )
        self.enterContext(
            patch.object(
                studio, "request", side_effect=AssertionError("unexpected network")
            )
        )
        self.client = app.test_client()
        self.post("/api/start", {})
        self.trial = self.enterContext(
            patch.object(studio, "trial", side_effect=self.run_offline)
        )

    def post(self, path, body):
        return self.client.post(path, headers=HEADERS, json=body)

    def run_offline(self, store, case, rev, report):
        prepared = checks.prepare(store, case, rev)
        self.t = prepared["trigger"]
        w = Workflow(store, case)
        w._log(
            rev,
            "agent_report",
            "superflow",
            guide=prepared["snapshot"][2],
            execution_id="offline",
            handoff=None,
            reason="unsupported_excerpt",
        )
        return {"ready": False, "reason": "unsupported_excerpt"}

    def upload(self, docs=None, **fields):
        form = {
            "applicant": "Pine Bakery",
            "body": "Please review both lines for a bakery in Ohio.",
            "email": "broker@agency.example",
            "consent": "test",
        }
        form.update(fields)
        form = MultiDict(form)
        for n, b in docs if docs is not None else [("business.pdf", pdf())]:
            form.add("documents", (BytesIO(b), n))
        response = self.client.post(
            "/api/upload",
            data=form,
            headers=HEADERS,
            content_type="multipart/form-data",
        )

        response.request.input_stream.close()
        return response

    def test_reject_before_inference(self):
        for docs in [
            [],
            [("empty.pdf", b"")],
            [("bad.xlsx", b"bad")],
            [("formulas.xlsx", workbook(True))],
            [("scan.pdf", b"not a PDF")],
            [("oversize.pdf", b"x" * (uploads.LIMIT + 1))],
            [("bad.exe", b"x")],
            [("a.pdf", pdf()), ("A.pdf", pdf())],
            [(str(i) + ".pdf", b"x") for i in range(4)],
        ]:
            with self.subTest(names=[n for n, _ in docs]):
                self.assertIn(self.upload(docs).status_code, (409, 413))
        for fields in [
            {"applicant": "ABC | Forged"},
            {"consent": ""},
            {"body": ""},
            {"email": "a@example.com\nBcc: b@example.com"},
        ]:
            self.assertEqual(self.upload(**fields).status_code, 409)
        self.trial.assert_not_called()
        self.assertFalse(self.post("/api/start", {}).json["items"])

    def test_transport_failure_is_atomic(self):
        self.trial.side_effect = RuntimeError("offline")
        self.assertEqual(self.upload().status_code, 409)
        self.assertFalse(self.post("/api/start", {}).json["items"])
        self.assertIsNone(self.client.get("/api/intake").json["intake"])

    def test_generic_evidence_is_not_a_decision_and_retains_its_sources(self):
        docs = [("overview.pdf", pdf()), ("inventory.xlsx", workbook())]
        res = self.upload(docs)
        self.assertEqual(res.status_code, 200, res.json)
        path = "/api/files/" + res.json["id"]
        file = self.client.get(path).json
        self.assertTrue(file["sourceReview"])
        self.assertEqual(self.upload(docs).status_code, 409)
        self.trial.assert_called_once()
        packet = json.loads(self.t["reader_input"])
        self.assertEqual(packet["mode"], "source_review")
        self.assertIn("B2  9400", packet["sources"][-1]["text"])
        output = synthetic_read(self.t)
        self.assertTrue(checks.replay(self.t, output)["can_prepare"])
        output["observations"][-1]["value"] = "invented facts"
        self.assertEqual(checks.replay(self.t, output)["reason"], "unsupported_excerpt")
        original = self.client.get(path + "/document/1/2")
        self.assertEqual(original.data, docs[1][1])
        self.assertIn("attachment", original.headers["Content-Disposition"])
        other = app.test_client()
        other.post("/api/start", json={}, headers=HEADERS)
        self.assertEqual(other.get(path).status_code, 404)

        def act(command, actor="sarah", why="Waiting for documented claims history"):
            return self.post(
                path,
                {
                    "snapshot": file["state"]["snapshot"],
                    "actor": actor,
                    "command": command,
                    "why": why,
                    "confirmed": True,
                },
            )

        for command in (
            "review",
            "decision",
            "reply",
            "source_reviewed",
            "live",
            "ask",
        ):
            self.assertEqual(act(command).status_code, 409)
        self.assertEqual(act("source_handoff", why="").status_code, 409)
        result = act("source_handoff")
        self.assertEqual(result.status_code, 200, result.json)
        self.assertEqual(result.json["file"]["owner"], "morgan")
        self.assertEqual(act("source_handoff").status_code, 409)
        self.post("/api/start", {"actor": "morgan"})
        file = self.client.get(path).json
        context = copilot.packet(
            {
                "messages": file["messages"],
                "subject": file["state"]["subject"],
                "revision": 1,
                "reviews": [],
                "deliveries": [],
            },
            file,
            "morgan",
            "What happened?",
            [],
        )
        self.assertIn("Waiting for documented claims history", json.dumps(context))
        self.assertEqual(act("decision", "morgan").status_code, 409)
        done = act("source_reviewed", "morgan").json["file"]
        self.assertTrue(done["complete"])
        self.assertFalse(done["state"]["decisions"])
        self.assertFalse(done["deliveries"])

    def test_reconciled_layout_requires_matching_business(self):
        sample = scenarios.library()[1]
        m = read_mail(scenarios.original(sample["id"]))
        self.assertEqual(len(m["attachments"]), 3)
        for applicant, source_only in [
            (sample["name"], False),
            ("A different company", True),
        ]:
            with patch("src.uploads.at_receipt", return_value={}):
                response = self.upload(
                    m["attachments"], applicant=applicant, body=sample["message"]
                )
            self.assertEqual(response.status_code, 200, response.json)
            file = self.client.get("/api/files/" + response.json["id"]).json
            self.assertIs(file["sourceReview"], source_only)
            self.assertEqual(bool(file["checks"]["schedules"]), not source_only)

    def test_expired_guide_upload_cannot_grant_policy_authority(self):
        sample = scenarios.library()[1]
        m = read_mail(scenarios.original(sample["id"]))
        with patch("src.uploads.at_receipt", return_value=None):
            response = self.upload(
                m["attachments"], applicant=sample["name"], body=sample["message"]
            )
        self.assertEqual(response.status_code, 200, response.json)
        file = self.client.get("/api/files/" + response.json["id"]).json
        self.assertTrue(file["sourceReview"] and file["policyPending"])
        self.assertEqual(file["checks"]["rules"], {})
        self.assertEqual(file["checks"]["authority"]["limits_usd"], {})
        self.assertTrue(checks.replay(self.t, synthetic_read(self.t))["can_prepare"])
