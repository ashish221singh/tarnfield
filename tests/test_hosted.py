"""Exercise the hosted HTTP contract and actual PostgreSQL queue without inference."""

import os
from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from src import app as desk
from src import jobs, studio, worker
from src.store import connect, initialize
from src.workflow import Workflow

BASE = "https://localhost"
HEADERS = {"X-Tarnfield": "demo"}
REF = "RWB-841"
FILE = "/api/files/" + REF


class HostedTests(TestCase):
    def setUp(self):
        with connect() as db:
            initialize(db)
        self.enterContext(
            patch.dict(
                os.environ, TARNFIELD_RUNS="1", WORKSPACE_RUNS="4", DAILY_RUNS="1000000"
            )
        )
        self.enterContext(
            patch.multiple(
                desk,
                create=True,
                HOSTED=True,
                RUNS=True,
                access="session",
                invite="x" * 40,
            )
        )
        self.enterContext(
            patch.dict(
                desk.app.config,
                TESTING=True,
                SEEDED_DEMO=False,
                LIVE_QUESTIONS=True,
                LIVE_REPLIES=True,
            )
        )
        self.enterContext(
            patch.object(studio, "request", side_effect=AssertionError("No network"))
        )
        self.enterContext(patch.object(jobs, "healthy", return_value=True))
        self.c = desk.app.test_client()
        self.enter(self.c)

    def post(self, path, data, status=200, c=None):
        reply = (c or self.c).post(path, json=data, headers=HEADERS, base_url=BASE)
        self.assertEqual(reply.status_code, status, reply.json)
        return reply.json

    def enter(self, c):
        self.post("/api/start", {}, 401, c)
        self.post("/api/access", {"invite": "no"}, 403, c)
        self.post("/api/access", {"invite": "x" * 40}, 200, c)
        self.assertFalse(self.post("/api/start", {}, 200, c)["items"])

    def get(self, url, status=200, c=None):
        result = (c or self.c).get(url, base_url=BASE)
        self.assertEqual(result.status_code, status, result.json)
        return result.json

    def intake(self):
        return self.post("/api/intake", {"sample": REF}, 202)["task"]

    @staticmethod
    def trial(store, case, rev, report, **_):
        jobs.reserve()
        report("running")
        w = Workflow(store, case)
        w._log(
            rev,
            "agent_report",
            "superflow",
            guide=w.view(rev)["snapshot"][2],
            execution_id="offline",
            handoff=None,
            reason="unsupported_excerpt",
        )
        return {"ready": False, "reason": "unsupported_excerpt"}

    def test_admission_poll_isolation_and_recovery(self):
        other = desk.app.test_client()
        self.enter(other)
        task = self.intake()
        url = f"/api/tasks/{task}"
        self.get(url, 404, other)
        self.assertEqual(self.get(url, 202)["stage"], "receive")
        self.assertEqual(self.post("/api/start", {})["intake"]["id"], REF)
        self.post("/api/start", {"fresh": True}, 409)
        self.post("/api/intake", {"sample": REF}, 409)
        with patch.object(studio, "trial", side_effect=self.trial) as execute:
            jobs._execute(task, worker.dispatch)
            jobs._execute(task, worker.dispatch, True)
            execute.assert_called_once()
        self.assertEqual(self.get(url)["id"], REF)
        self.assertEqual(self.get(FILE)["rev"], 1)
        self.get(FILE, 404, other)
        self.post("/api/intake", {"sample": REF}, 409)

    def test_chat_reply_and_replay(self):
        with patch.object(studio, "trial", side_effect=self.trial):
            jobs._execute(self.intake(), worker.dispatch)
        token = self.get(FILE)["state"]["snapshot"]
        job = str(uuid4())
        body = {
            "job": job,
            "actor": "sarah",
            "snapshot": token,
            "lastTurn": 0,
            "question": "What is missing?",
        }
        task = self.post(FILE + "/copilot", body, 202)["task"]
        self.assertEqual(self.post("/api/start", {})["pending"]["id"], task)
        self.post("/api/start", {"actor": "morgan"}, 409)

        def answer(packet, report):
            jobs.reserve()
            report("running")
            return "offline", {
                "supported": False,
                "answer": {},
                "reason": "unsupported_meaning",
            }

        with patch.object(desk.copilot, "execute", side_effect=answer):
            jobs._execute(task, worker.dispatch)
        self.assertEqual(
            self.get(FILE + "/copilot/progress/" + job)["stages"], ["running"]
        )
        self.assertEqual(
            self.get(f"/api/tasks/{task}")["turns"][0]["question"], body["question"]
        )
        chat_task = task
        self.post(FILE + "/copilot", body, 409)
        asked = self.post(
            FILE,
            {
                "command": "ask",
                "actor": "sarah",
                "snapshot": token,
                "operation": "question",
                "topics": ["schedule", "installer"],
            },
        )["file"]
        reply = {
            "command": "reply",
            "reply": "01",
            "actor": "sarah",
            "job": str(uuid4()),
            "snapshot": asked["state"]["snapshot"],
        }
        task = self.post(FILE, reply, 202)["task"]
        with patch.object(
            studio, "trial", side_effect=studio.CapacityError(studio.NO_CREDITS)
        ):
            jobs._execute(task, worker.dispatch)
        self.assertEqual(self.get(f"/api/tasks/{task}")["file"]["rev"], 2)
        self.post(FILE, reply, 409)
        self.get("/api/tasks/" + str(chat_task), 409)
        self.assertEqual(self.get(FILE)["rev"], 2)

    def test_caps_and_worker_unavailable(self):
        with patch.object(jobs, "healthy", return_value=False):
            self.post("/api/intake", {"sample": REF}, 409)
        with patch.object(studio, "trial", side_effect=self.trial):
            for key in ("WORKSPACE_RUNS", "DAILY_RUNS"):
                with patch.dict(os.environ, {key: "0"}):
                    task = self.intake()
                    with self.assertRaises(jobs.LimitReached):
                        jobs._execute(task, worker.dispatch)
                    self.assertEqual(
                        self.get(f"/api/tasks/{task}", 409)["error"], jobs.LIMIT
                    )
                    self.assertFalse(self.post("/api/start", {})["items"])
        with self.assertRaises(RuntimeError):
            jobs.reserve()

    def test_public_entry_isolated_and_still_capped(self):
        with patch.object(desk, "PUBLIC", True):
            first, second = desk.app.test_client(), desk.app.test_client()
            self.post("/api/intake", {"sample": REF}, 401, first)
            for c in (first, second):
                data = self.post("/api/start", {}, c=c)
                self.assertFalse(data["items"])
                self.assertTrue(data["interpretation"] and data["liveReplies"])
                self.assertEqual(len(data["library"]), 12)
            task = self.post("/api/intake", {"sample": REF}, 202, first)["task"]
            with patch.object(studio, "trial", side_effect=self.trial):
                jobs._execute(task, worker.dispatch)
            self.get(FILE, 200, first)
            self.get(FILE, 404, second)
            self.get(f"/api/tasks/{task}", 404, second)
            with patch.dict(os.environ, TARNFIELD_PUBLIC="1", DAILY_RUNS="0"):
                self.assertEqual(
                    self.post("/api/intake", {"sample": REF}, 409, second)["error"],
                    jobs.LIMIT,
                )

    def test_temporary_cap_expires_without_restart(self):
        day = date(2026, 12, 31)
        with patch.dict(os.environ, DAILY_RUNS="20", DAILY_RUNS_OVERRIDE=f"{day}:30"):
            self.assertEqual(jobs.daily_limit(day), 30)
            self.assertEqual(jobs.daily_limit(day - timedelta(days=1)), 20)
            self.assertEqual(jobs.daily_limit(day + timedelta(days=1)), 20)
            with patch.dict(os.environ, DAILY_RUNS="0"):
                self.assertEqual(jobs.daily_limit(day), 0)
            with patch.dict(os.environ, DAILY_RUNS_OVERRIDE=f"{day}:invalid"):
                self.assertEqual(jobs.daily_limit(day), 20)

    def test_combined_service_separates_credentials(self):
        from src.host import environments

        env = {
            "TARNFIELD_HOSTED": "1",
            "TARNFIELD_COMBINED": "1",
            "TARNFIELD_RUNS": "1",
            "TARNFIELD_SECRET": "session",
            "LYZR_API_KEY": "worker",
            "TARNFIELD_INVITE": "link",
            "DAILY_RUNS": "20",
            "DAILY_RUNS_OVERRIDE": "2026-12-31:30",
            "WORKSPACE_RUNS": "20",
        }
        web, consumer = environments(env)
        self.assertEqual(web["DAILY_RUNS_OVERRIDE"], consumer["DAILY_RUNS_OVERRIDE"])
        self.assertNotIn("LYZR_API_KEY", web)
        self.assertEqual(consumer["LYZR_API_KEY"], "worker")
        for key in ("TARNFIELD_SECRET", "TARNFIELD_INVITE"):
            self.assertNotIn(key, consumer)
        for change in (
            {"TARNFIELD_COMBINED": "0"},
            {"LYZR_API_KEY": ""},
            {"DAILY_RUNS": "0"},
        ):
            with self.assertRaises(RuntimeError):
                environments(env | change)
