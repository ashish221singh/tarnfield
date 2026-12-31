"""Local web integration tests. Block live calls, including on startup and reset."""

from unittest import TestCase
from unittest.mock import patch

from src.app import app

HEADERS = {"X-Tarnfield": "demo"}
FILE = "/api/files/RWB-841"


class DemoDesk(TestCase):
    def setUp(self):
        config = patch.dict(app.config, SEEDED_DEMO=True, LIVE_REPLIES=False)
        config.start()
        self.addCleanup(config.stop)
        p = patch(
            "src.app.studio.trial",
            side_effect=AssertionError("unexpected live request"),
        )
        self.trial = p.start()
        self.addCleanup(p.stop)
        self.client = app.test_client()
        self.queue = self.post("/api/start", {})
        self.original = self.client.get(FILE).json

    def post(self, url, data, status=200):
        r = self.client.post(url, json=data, headers=HEADERS)
        self.assertEqual(r.status_code, status, r.status)
        return r.json

    def act(self, record, command, status=200, **body):
        payload = {
            "snapshot": record["state"]["snapshot"],
            "command": command,
            "actor": "sarah",
            **body,
        }
        result = self.post(FILE, payload, status)
        return result.get("file", result) if result else None

    def ask(self):
        return self.act(
            self.original, "ask", topics=["schedule", "installer"], operation="question"
        )

    @patch.dict(app.config, LIVE_REPLIES=True)
    @patch.dict("os.environ", LYZR_API_KEY="offline")
    def test_reply_progress_is_private_and_transient(self):
        from uuid import uuid4

        job = str(uuid4())
        url = FILE + "/reply/progress/" + job
        other = app.test_client()
        other.post("/api/start", json={}, headers=HEADERS)

        def trial(*args, report, **kwargs):
            self.assertEqual(self.client.get(FILE).json["rev"], 2)
            seen = ["matching", "saved"]
            for phase in (
                "running",
                "validate",
                "reviewing",
                "correcting",
                "rechecking",
                "recording",
            ):
                report(phase)
                seen.append(phase)
                self.assertEqual(self.client.get(url).json["stages"], seen)
                self.assertEqual(other.get(url).json["stages"], [])
            raise TimeoutError()

        self.trial.side_effect = trial
        before = self.ask()
        after = self.act(before, "reply", reply="01", job=job)
        self.assertEqual(after["rev"], 2)
        self.assertEqual(self.client.get(url).json["stages"], [])
        self.trial.assert_called_once()

    def test_fresh_samples_replay_only_matching_file(self):
        self.assertEqual(len(self.queue["items"]), 12)
        for item in self.queue["items"]:
            r = self.client.get("/api/files/" + item["id"]).json
            self.assertEqual(
                bool(r["state"]["recommendation"]), item["id"] == "RWB-841"
            )
        report = self.original["state"]["recommendation"]["details"]
        self.assertTrue(report["replay"])
        self.assertEqual(len(report["reader_output"]["observations"]), 13)
        self.assertEqual(len(report["handoff"]["findings"]), 4)
        self.assertFalse(self.original["state"]["decisions"])
        pdf = self.client.get(FILE + "/document/1/1")
        self.assertTrue(pdf.data.startswith(b"%PDF"))
        pdf.close()
        self.trial.assert_not_called()

    def test_letter_matches_approved_preview(self):
        draft = self.original["clarification"]
        expected = "\n\n".join(
            [
                draft["greeting"],
                draft["questions"]["installer"],
                draft["questions"]["schedule"],
                draft["closing"],
            ]
        )
        self.assertTrue(expected.startswith("Hi Lee,"))
        self.assertIn("Canton", expected)
        self.assertIn("Sarah Mitchell", expected)
        sent = self.ask()["deliveries"][0]["payload"]
        self.assertEqual(sent["text"], expected)
        self.assertEqual(sent["topics"], ["installer", "schedule"])
        self.trial.assert_not_called()

    @patch.dict(app.config, LIVE_REPLIES=True)
    @patch.dict("os.environ", LYZR_API_KEY="offline")
    def test_reply_survives_analysis_failure(self):
        self.trial.side_effect = TimeoutError()
        previous = self.ask()
        current = self.act(previous, "reply", reply="01")
        self.assertEqual(current["rev"], 2)
        self.assertIsNone(current["state"]["recommendation"]["details"]["handoff"])
        self.assertEqual(len(current["deliveries"]), 1)
        self.act(previous, "reply", 409, reply="01")
        self.trial.assert_called_once()
        self.assertEqual(self.trial.call_args.args[2], 2)

    @patch.dict(app.config, LIVE_REPLIES=True)
    @patch.dict("os.environ", LYZR_API_KEY="offline")
    def test_credit_failure_keeps_reply_and_does_not_resubmit(self):
        from src import studio

        self.trial.side_effect = studio.CapacityError()
        previous = self.ask()
        current = self.act(previous, "reply", reply="01")
        self.assertEqual(current["rev"], 2)
        self.assertTrue(current["credits_exhausted"])
        self.assertIsNone(current["state"]["recommendation"]["details"]["handoff"])
        self.assertEqual(self.client.get(FILE).json["messages"], current["messages"])
        self.assertTrue(self.client.get(FILE).json["credits_exhausted"])
        self.act(previous, "reply", 409, reply="01")
        self.trial.assert_called_once()
        self.assertEqual(self.trial.call_args.args[2], 2)
        resolved = self.act(
            current,
            "resolve",
            topic="schedule",
            source="r2-a1",
            why="Canton is present",
        )
        self.assertNotIn("schedule", resolved["state"]["questions"])
        self.assertIn("installer", resolved["state"]["questions"])
        self.trial.assert_called_once()

    @patch.dict(app.config, LIVE_REPLIES=True)
    @patch.dict("os.environ", LYZR_API_KEY="offline")
    def test_busy_agent_still_saves_the_reply(self):
        with patch("src.app.live_lock") as lock:
            lock.acquire.return_value = False
            file = self.act(self.ask(), "reply", reply="01")
        self.assertEqual(file["rev"], 2)
        self.assertEqual(
            file["state"]["recommendation"]["details"]["reason"], "agent_busy"
        )
        self.assertFalse(file["credits_exhausted"])
        self.trial.assert_not_called()

    @patch.dict(app.config, LIVE_QUESTIONS=True)
    @patch.dict("os.environ", LYZR_API_KEY="offline")
    def test_no_credit_chat_failure_keeps_history_unchanged(self):
        from src import studio

        body = {
            "actor": "sarah",
            "question": "What changed?",
            "snapshot": self.original["state"]["snapshot"],
            "lastTurn": 0,
        }
        for failure in [
            studio.CapacityError(),
            ("test", {"reason": "credits_exhausted"}),
        ]:
            with patch("src.app.copilot.execute", side_effect=[failure]):
                error = self.post(FILE + "/copilot", body, 409)
                self.assertEqual(error["error"], studio.NO_CREDITS)
            self.assertFalse(self.client.get(FILE).json["copilot"])

    def test_partial_reply_waits_until_second_source(self):
        x = self.act(self.ask(), "reply", reply="01")
        self.assertIsNone(x["state"]["recommendation"])
        self.assertEqual(x["answers"]["installer"], {})
        for source in ["r2-email", "r2-a1"]:
            self.act(
                x,
                "resolve",
                409,
                topic="installer",
                source=source,
                why="No confirmation in this email",
            )
        x = self.act(
            x, "resolve", topic="schedule", source="r2-a1", why="Canton is present"
        )
        self.assertIn("sarah", x["waiting"])
        self.assertNotIn("sarah", x["todo"])
        x = self.act(x, "reply", reply="02")
        self.assertIn("sarah", x["todo"])
        x = self.act(
            x,
            "resolve",
            topic="installer",
            source="r3-email",
            why="Customer contracts directly",
        )
        self.assertEqual(x["state"]["questions"], {})
        self.assertEqual(len(x["deliveries"]), 1)

    def test_ambiguous_reply_and_consolidated_reply(self):
        x = self.act(self.ask(), "reply", reply="unclear")
        self.assertFalse(any(x["answers"].values()))
        self.assertEqual(len(x["state"]["questions"]), 2)
        self.post("/api/start", {"fresh": True})
        self.original = self.client.get(FILE).json
        x = self.act(self.ask(), "reply", reply="alternative")
        self.assertTrue(all(x["answers"].values()))
        self.assertEqual(len(x["state"]["questions"]), 2)

    def test_workspace_and_profile_isolation(self):
        other = app.test_client()
        self.assertEqual(other.get(FILE).status_code, 401)
        self.ask()
        other.post("/api/start", json={}, headers=HEADERS)
        x = other.get(FILE).json
        self.assertEqual(x["state"]["questions"], {})
        self.act(x, "reply", 409, reply="01")
        self.act(self.original, "reply", 409, reply="01")
        self.post("/api/start", {"actor": "alex"})
        x = self.client.get(FILE).json
        self.act(x, "reply", 409, reply="01")
        self.act(x, "live", 409, actor="alex", confirmed=True)
        self.act(
            x,
            "decide",
            409,
            actor="alex",
            action="quote",
            line="package",
            why="Unauthorized",
        )
        self.trial.assert_not_called()

    def test_studio_failure_withholds_old_advice(self):
        self.act(self.original, "live", 409)
        self.trial.assert_not_called()
        self.trial.side_effect = TimeoutError("Simulated outage")
        self.act(self.original, "live", 409, confirmed=True)
        self.trial.assert_called_once()
        x = self.client.get(FILE).json
        self.assertIsNone(x["state"]["recommendation"]["details"]["handoff"])
        self.assertEqual(x["state"]["decisions"], {})
        self.assertEqual(x["deliveries"], [])
        self.assertEqual(
            self.trial.call_args.kwargs["expected"], self.original["state"]["snapshot"]
        )

    def test_origin_and_unknown_fields(self):
        self.assertEqual(self.client.post("/api/start", json={}).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/start",
                json={},
                headers={**HEADERS, "Origin": "https://wrong.example"},
            ).status_code,
            403,
        )
        self.act(self.original, "review", 409, identity=True, schedule="fiction")
        self.act(self.original, "agent_report", 400)
        self.trial.assert_not_called()

    def test_team_questions_stay_internal_and_return_to_requester(self):
        x = self.act(
            self.original,
            "team_question",
            topic="schedule",
            message="Which site?",
            source="r1-a2",
            recipient="morgan",
        )
        question = x["team"][0]["ask"]["sequence"]
        self.assertIn("Answer Sarah", x["todo"]["morgan"])
        self.assertFalse(x["state"]["questions"])
        self.assertEqual(x["deliveries"], [])
        self.act(x, "team_reply", 409, message="Wrong reviewer", question=question)
        y = self.act(x, "reply", reply="01")
        self.assertEqual(y["team"][0]["ask"]["revision"], 1)
        self.post("/api/start", {"actor": "morgan"})
        z = self.act(
            y,
            "team_reply",
            actor="morgan",
            message="Canton. Review the new schedule.",
            question=question,
        )
        self.assertIn("Read reply", z["todo"]["sarah"])
        self.assertEqual(z["team"][0]["reply"]["revision"], 2)
        self.act(z, "team_closed", 409, actor="morgan", question=question)
        self.post("/api/start", {"actor": "sarah"})
        end = self.act(z, "team_closed", question=question)
        self.assertTrue(end["team"][0]["closed"])
        self.assertNotIn("Read reply", end["todo"]["sarah"])
        self.assertFalse(end["state"]["decisions"])
        self.assertEqual(end["deliveries"], [])
        self.trial.assert_not_called()

    def test_internal_questions_reject_unknown_sources_and_actors(self):
        for recipient, source in [
            ("alex", "r1-email"),
            ("sarah", "r1-email"),
            ("broker", "r1-email"),
            ("morgan", "r2-email"),
        ]:
            self.act(
                self.original,
                "team_question",
                409,
                topic="limits",
                message="Which limit?",
                recipient=recipient,
                source=source,
            )
        self.act(self.original, "team_question", 409, message=" ", recipient="morgan")
        self.act(self.original, "team_reply", 409, message="No thread", question=-1)
        self.assertFalse(self.client.get(FILE).json["team"])


class OfflineSuperFlowRoute(TestCase):
    @patch.dict(app.config, SEEDED_DEMO=True)
    def test_confirmed_route_through_recorded_transport(self):
        """Exercise trial via HTTP endpoint. All outbound traffic stops at the transport."""
        import json

        from src import preparer, studio
        from src.store import ROOT
        from tests.test_checks import execution

        c = app.test_client()
        sample = json.loads((ROOT / "config/elmstead-recording.json").read_text())
        calls = []

        def transport(path, body=None):
            calls.append(path)
            if path == "/api/workflows/saved":
                return {"flow_data": preparer.graph("reader", "preparer")}
            if path == "/api/workflows/execute":
                self.assertEqual(body["workflow_id"], "saved")
                self.assertEqual(body["environment"], "test")
                trigger = body["input"][0]
                self.assertEqual(json.loads(trigger["reader_input"]), sample["packet"])
                result = execution(trigger, sample["reader"])
                nodes = result["node_outputs"]
                gate = nodes.pop("Ready for preparation")["0"][0]
                advice = sample["preparer"]
                verified = preparer.replay(gate, advice)
                nodes["Prepare brief"] = {
                    "0": [gate | {"status": "completed", "output": advice}]
                }
                nodes["Check recommendations"] = {"0": [verified]}
                nodes["Ready for human review"] = {"0": [verified], "1": []}
                nodes["Human review"] = {"0": [verified]}
                transport.result = result
                return {"execution_id": "run"}
            self.assertEqual(path, "/api/executions/run")
            return transport.result

        with (
            patch.object(studio, "request", side_effect=transport),
            patch(
                "src.reviewer.evaluate",
                return_value={"accepted": True, "execution": "fixture"},
            ),
            patch.object(
                studio,
                "provision",
                return_value=("saved", preparer.graph("reader", "preparer")),
            ),
        ):
            c.post("/api/start", json={}, headers=HEADERS)
            token = c.get(FILE).json["state"]["snapshot"]
            reply = c.post(
                FILE,
                headers=HEADERS,
                json={
                    "snapshot": token,
                    "command": "live",
                    "confirmed": True,
                    "actor": "sarah",
                },
            )
            self.assertEqual(reply.status_code, 200)
            state = reply.json["file"]["state"]
            self.assertEqual(state["recommendation"]["details"]["execution_id"], "run")
            self.assertEqual(
                len(state["recommendation"]["details"]["handoff"]["findings"]), 4
            )
            self.assertFalse(state["decisions"])
            self.assertEqual(calls.count("/api/workflows/execute"), 1)
