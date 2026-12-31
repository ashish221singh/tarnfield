"""Exercise the full question route offline. No test may contact Studio."""

import json
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from src import copilot
from src.app import app

FILE = "/api/files/RWB-841"
HEADERS = {"X-Tarnfield": "demo"}


def supported():
    return {
        "status": "supported",
        "explanation": "The broker asks for all five warehouses.",
        "citations": [
            {"id": "r1-email", "quote": "All five warehouses should be included."}
        ],
    }


def execution(trigger, answer, rid):
    checked = copilot.guard(trigger, answer)
    passed = checked["supported"]
    outputs = [
        trigger,
        {**trigger, "status": "completed", "output": json.dumps(answer)},
        checked,
    ]
    nodes = {k: {"0": [v]} for k, v in zip(copilot.STEPS, outputs)}
    nodes[copilot.STEPS[3]] = {
        "0": [checked] if passed else [],
        "1": [] if passed else [checked],
    }
    nodes[copilot.STEPS[4 if passed else 5]] = {"0": [checked]}
    return {"status": "completed", "execution_id": rid, "node_outputs": nodes}


class CopilotTests(TestCase):
    def setUp(self):
        self.review = self.enterContext(
            patch(
                "src.reviewer.evaluate",
                return_value={"accepted": True, "execution": "fixture"},
            )
        )
        config = patch.dict(
            app.config, SEEDED_DEMO=True, LIVE_QUESTIONS=True, LIVE_REPLIES=False
        )
        key = patch.dict("os.environ", LYZR_API_KEY="offline")
        config.start()
        key.start()
        self.addCleanup(config.stop)
        self.addCleanup(key.stop)
        self.transport = patch(
            "src.studio.request", side_effect=AssertionError("Live network forbidden")
        )
        self.api = self.transport.start()
        self.addCleanup(self.transport.stop)
        self.c = app.test_client()
        self.queue = self.post("/api/start", {})
        self.file = self.c.get(FILE).json
        self.base = {
            "actor": "sarah",
            "question": "What did the broker request?",
            "snapshot": self.file["state"]["snapshot"],
            "lastTurn": 0,
        }
        self.trigger = {
            "run_ref": "unique",
            "question_input": json.dumps(
                {
                    "question": "Which sites?",
                    "sources": [
                        {
                            "id": "r1-email",
                            "text": "All five warehouses should be included.",
                        }
                    ],
                }
            ),
        }

    def post(self, url, body, status=200):
        r = self.c.post(url, json=body, headers=HEADERS)
        self.assertEqual(r.status_code, status, r.json.get("error"))
        return r.json

    def ask(self, status=200, **body):
        return self.post(FILE + "/copilot", {**self.base, **body}, status)

    def test_long_thread_recalls_older_question_without_reusing_unverified_answers(
        self,
    ):
        first = "Who checks sprinkler inspections?"
        questions = [
            first,
            *[f"Any mail update {i}?" for i in range(10)],
            "Remind me about sprinkler inspections.",
        ]

        def reply(packet):
            return uuid4().hex, {
                "supported": False,
                "answer": "",
                "reason": "insufficient",
            }

        with patch.object(copilot, "execute", side_effect=reply) as run:
            last = 0
            for q in questions:
                last = self.ask(question=q, lastTurn=last)["turns"][0]["turn"]
            recalled = run.call_args.args[0]["previous"]
            self.assertEqual(
                [r["question"] for r in recalled], [first, *questions[-9:-1]]
            )
            self.assertTrue(all(r["answer"] == "" for r in recalled))
        case = self.c.get(FILE).json
        self.assertEqual([r["question"] for r in case["conversation"]], questions)
        self.assertTrue(
            all(r["created"] and r["at_event"] for r in case["conversation"])
        )

    def test_local_lookup_is_context_only(self):
        for bad in ["", "A" * 501, 1, {"sources": []}, "bad\x00input"]:
            self.ask(409, recentLookup=bad)
        self.api.assert_not_called()
        with patch.object(copilot, "execute") as run:
            run.return_value = (
                "lookup-" + uuid4().hex,
                {"supported": False, "answer": "", "reason": "insufficient"},
            )
            self.ask(
                recentLookup="Who hires the installer?",
                question="What does that imply?",
            )
            packet = run.call_args.args[0]
            self.assertEqual(
                packet["previous"],
                [{"question": "Who hires the installer?", "answer": ""}],
            )
            self.assertEqual(packet["question"], "What does that imply?")
            self.assertNotIn("recentLookup", {s["id"] for s in packet["sources"]})

    def test_invalid_and_insufficient_never_return_text(self):
        for override in [
            {"citations": []},
            {"citations": [{"id": "r2-email", "quote": "All five warehouses"}]},
            {"citations": [{"id": "r1-email", "quote": "A fictional passage"}]},
            {"explanation": "The file is worth $21,000,000."},
            {"explanation": "You may quote now."},
            {"action": "refer"},
            {"status": "insufficient"},
        ]:
            checked = copilot.guard(self.trigger, {**supported(), **override})
            self.assertFalse(checked["supported"])
            self.assertEqual(checked["answer"], "")
        packet = json.loads(self.trigger["question_input"])
        packet["question"] = "Who has authority?"
        self.assertEqual(
            copilot.guard(
                {**self.trigger, "question_input": json.dumps(packet)}, supported()
            )["reason"],
            "guide",
        )

    def test_replay_rejects_wrong_run_branch_and_modified_agent(self):
        result = execution(self.trigger, supported(), "test")
        self.assertTrue(copilot.verify(self.trigger, "test", result)["supported"])
        with self.assertRaises(ValueError):
            copilot.verify(self.trigger, "other", result)
        with self.assertRaises(ValueError):
            copilot.verify({**self.trigger, "run_ref": "stale"}, "test", result)
        nodes = result["node_outputs"]
        nodes[copilot.STEPS[5]] = {"0": []}
        with self.assertRaises(ValueError):
            copilot.verify(self.trigger, "test", result)
        del nodes[copilot.STEPS[5]]
        nodes[copilot.STEPS[1]]["0"][0]["output"] = "invalid"
        with self.assertRaises(ValueError):
            copilot.verify(self.trigger, "test", result)

    def test_operator_can_disable_interpretation(self):
        self.assertTrue(self.queue["interpretation"])
        with patch.dict(app.config, LIVE_QUESTIONS=False):
            self.assertFalse(self.post("/api/start", {})["interpretation"])
            self.ask(409, confirmed=True)
        self.api.assert_not_called()

    def test_case_guards(self):
        for changed in [
            {"actor": "morgan"},
            {"snapshot": []},
            {"lastTurn": 8},
            {"question": " "},
            {"question": "x" * 501},
        ]:
            self.ask(409, **changed)
        self.api.assert_not_called()

    def test_all_reviewers_can_ask_without_changing_case_or_sharing_history(self):
        with patch.object(copilot, "execute") as run:
            for actor in ("sarah", "morgan", "riley", "jamie", "alex"):
                self.assertTrue(
                    self.post("/api/start", {"actor": actor})["interpretation"]
                )
                before = self.c.get(FILE).json
                self.assertEqual(before["copilot"], [])
                run.return_value = (
                    uuid4().hex,
                    {"supported": False, "answer": "", "reason": "insufficient"},
                )
                self.ask(actor=actor, snapshot=before["state"]["snapshot"])
                self.assertEqual(run.call_args.args[0]["reviewer"], actor)
                self.assertEqual(run.call_args.args[0]["previous"], [])
                after = self.c.get(FILE).json
                self.assertEqual(len(after["copilot"]), 1)
                for key in ("state", "history", "deliveries"):
                    self.assertEqual(before[key], after[key])
        self.api.assert_not_called()

    def test_route_contract_isolation_history_and_follow_up(self):
        packets = []

        def transport(path, body=None):
            if path == "/v3/agents/":
                return [{**copilot.config(), "_id": "a"}]
            if path == "/api/workflows":
                return [{"flow_name": copilot.FLOW, "flow_id": "f"}]
            if path == "/api/workflows/f":
                return {"flow_name": copilot.FLOW, "flow_data": copilot.graph("a")}
            if path == "/api/workflows/execute":
                self.assertEqual(body["workflow_id"], "f")
                self.assertEqual(body["environment"], "test")
                packets.append(body["input"][0])
                return {"execution_id": "x" + str(len(packets))}
            self.assertEqual(path, "/api/executions/x" + str(len(packets)))
            return execution(packets[-1], supported(), "x" + str(len(packets)))

        self.api.side_effect = transport
        turn = self.ask()["turns"][0]
        self.assertTrue(turn["response"]["supported"])
        self.assertEqual(turn["response"]["citations"][0]["title"], "Broker email")
        self.ask(409)
        self.assertEqual(len(packets), 1)
        self.ask(lastTurn=turn["turn"], question="What else?")
        p = json.loads(packets[-1]["question_input"])
        self.assertEqual(p["previous"][0]["question"], self.base["question"])
        self.assertNotIn(self.base["snapshot"][0], packets[-1]["question_input"])
        self.assertIn("guide-A1", {s["id"] for s in p["sources"]})
        updated = self.c.get(FILE).json
        self.assertEqual(updated["state"], self.file["state"])
        self.assertEqual(updated["history"], self.file["history"])
        self.assertEqual(updated["deliveries"], [])
        self.assertEqual(len(updated["copilot"]), 2)
        self.assertEqual(self.c.get("/api/files/NCP-204").json["copilot"], [])
        self.post("/api/start", {"actor": "morgan"})
        self.assertEqual(self.c.get(FILE).json["copilot"], [])
        self.post("/api/start", {"fresh": True})
        self.assertEqual(self.c.get(FILE).json["copilot"], [])

    def test_changed_file_while_waiting(self):
        def mutate(packet):
            self.post(
                FILE,
                {
                    "actor": "sarah",
                    "command": "ask",
                    "topics": ["schedule"],
                    "operation": "ask",
                    "snapshot": self.base["snapshot"],
                },
            )
            return str(uuid4()), {
                "supported": False,
                "answer": "",
                "reason": "insufficient",
            }

        with patch("src.copilot.execute", side_effect=mutate):
            self.assertIn("File changed", self.ask(409)["error"])
        self.assertEqual(self.c.get(FILE).json["copilot"], [])

    def test_failure_and_withholding(self):
        with patch("src.copilot.execute", side_effect=TimeoutError("private")):
            self.assertNotIn("private", self.ask(409)["error"])
        self.assertEqual(self.c.get(FILE).json["copilot"], [])
        result = execution(
            self.trigger, {**supported(), "explanation": "Invented $800"}, "run"
        )
        checked = copilot.verify(self.trigger, "run", result)
        with patch("src.copilot.execute", return_value=("run", checked)):
            saved = self.ask()["turns"][0]["response"]
            self.assertFalse(saved["supported"])
            self.assertEqual(saved["explanation"], "")
            self.assertEqual(saved["citations"], [])

    def test_drift_halts_before_paid_execution(self):
        self.api.side_effect = [
            [{**copilot.config(), "_id": "a"}],
            [{"flow_name": copilot.FLOW, "flow_id": "f"}],
            {"flow_name": copilot.FLOW, "flow_data": {}},
        ]
        self.ask(409)
        self.assertEqual(self.api.call_count, 3)

    def test_packet_reconciles_broker_replacement_without_changing_old_evidence(self):
        packets = []

        def capture(packet):
            packets.append(packet)
            return str(uuid4()), {
                "supported": False,
                "answer": "",
                "reason": "insufficient",
            }

        with patch("src.copilot.execute", side_effect=capture):
            self.ask()
            sent = self.post(
                FILE,
                {
                    "actor": "sarah",
                    "command": "ask",
                    "topics": ["schedule", "installer"],
                    "operation": "sample",
                    "snapshot": self.base["snapshot"],
                },
            )["file"]
            changed = self.post(
                FILE,
                {
                    "actor": "sarah",
                    "command": "reply",
                    "reply": "01",
                    "snapshot": sent["state"]["snapshot"],
                },
            )["file"]
            self.assertEqual(changed["copilot"], [])
            saved = self.c.get(FILE).json["conversation"]
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["question"], self.base["question"])
            self.assertIsNone(saved[0]["answer"])
            self.assertEqual(self.c.get("/api/files/NCP-204").json["conversation"], [])
            self.ask(snapshot=changed["state"]["snapshot"], question="What changed?")
        old, new = [{s["id"]: s["text"] for s in p["sources"]} for p in packets]
        self.assertEqual(
            old["check-r1-a2"].splitlines()[:5], new["check-r1-a2"].splitlines()[:5]
        )
        self.assertIn("$18,500,000", old["check-r1-a2"])
        self.assertIn("Canton", old["check-r1-a2"])
        self.assertIn("$24,500,000", new["check-r2-a1"])
        events = "\n".join(v for k, v in new.items() if k.startswith("event-"))
        self.assertIn("Message sent to the broker in the simulated mailbox.", events)
        self.assertIn("The broker replied with a new submission revision.", events)
        self.assertIn("Subtotal change: $6,000,000", new["check-r2-a1"])
        self.assertIn("New broker evidence needs verification", new["work"])
        self.assertIn("installer", new["work"])
        context = packets[1]["previous"]
        self.assertEqual(len(context), 1)
        self.assertEqual(context[0]["question"], self.base["question"])
        self.assertEqual(context[0]["answer"], "")
        self.assertIn("Earlier status, revision 1", context[0]["context"])
        self.assertIn("Verify each answer separately", new["work"])
        events = "\n".join(
            text for key, text in new.items() if key.startswith("event-")
        )
        self.assertIn("Earlier revision", events)
        self.assertIn("Recorded replay", events)
        self.assertIn("current: No", events)
        self.assertIn(sent["deliveries"][0]["payload"]["text"], events)
        self.assertNotIn("operation:", events)
        self.assertNotIn("execution id", events)
        self.assertFalse(any(k.startswith("finding-") for k in new))

    def test_work_navigation_is_citable_and_context_is_scoped(self):
        packets = []

        def run(packet):
            packets.append(packet)
            if len(packets) == 1:
                return uuid4().hex, {
                    "supported": False,
                    "reason": "invalid",
                    "answer": "",
                }
            answer = {
                "status": "supported",
                "explanation": "Check the flagged details and review a draft reply to Lee Chen before sending it.",
                "citations": [
                    {
                        "id": "work",
                        "quote": "Check the flagged details and review a draft reply to Lee Chen before sending it.",
                    }
                ],
            }
            trigger = {"run_ref": "test", "question_input": json.dumps(packet)}
            run_id = uuid4().hex
            return run_id, copilot.verify(
                trigger, run_id, execution(trigger, answer, run_id)
            )

        with patch.object(copilot, "execute", side_effect=run):
            q = "where this file is?"
            first = self.ask(question=q)["turns"][0]
            second = self.ask(
                question="I am asking what to do on this case now",
                lastTurn=first["turn"],
            )["turns"][0]
            self.assertTrue(second["response"]["supported"])
            self.assertEqual(packets[-1]["previous"], [{"question": q, "answer": ""}])
            self.assertNotIn("whether this reviewer is done", packets[0]["task"])
            self.assertIn("does not establish completion", packets[0]["task"])
            work = next(s["text"] for s in packets[0]["sources"] if s["id"] == "work")
            self.assertIn("Current assignment: Action required now.", work)
            for label in (
                "My work → Needs action",
                "Case details & history",
                "Sarah Mitchell",
                "Canton",
                "Morgan Ellis",
            ):
                self.assertIn(label, work)
            sent = self.post(
                FILE,
                {
                    **self.base,
                    "operation": "private-id",
                    "command": "ask",
                    "topics": ["schedule"],
                },
            )["file"]
            self.ask(question="What is pending?", snapshot=sent["state"]["snapshot"])
            self.assertEqual(
                packets[-1]["previous"][-1]["answer"], second["response"]["explanation"]
            )
            self.assertIn("Earlier status", packets[-1]["previous"][-1]["context"])
            self.assertNotIn("private-id", json.dumps(packets[-1]))
            self.assertIn("My work → Waiting", packets[-1]["sources"][0]["text"])
            self.assertIn(
                "Current assignment: Waiting.", packets[-1]["sources"][0]["text"]
            )
            other = "/api/files/NCP-204"
            self.post(
                other + "/copilot",
                {**self.base, "snapshot": self.c.get(other).json["state"]["snapshot"]},
            )
            self.assertEqual(packets[-1]["previous"], [])
            self.post("/api/start", {"fresh": True})
            self.ask(snapshot=self.c.get(FILE).json["state"]["snapshot"])
            self.assertEqual(packets[-1]["previous"], [])

    def test_decision_delivery_and_audit_memory_without_private_identifiers(self):
        path = "/api/files/NCP-204"

        def act(actor, command, **fields):
            self.post("/api/start", {"actor": actor})
            snap = self.c.get(path).json["state"]["snapshot"]
            return self.post(
                path, dict(actor=actor, command=command, snapshot=snap, **fields)
            )["file"]

        reviewed = act(
            "sarah",
            "review",
            scope="package",
            identity=True,
            uses=["warehouse", "warehouse"],
            schedule="r1-a2",
            report="r1-a3",
            industry="office_furniture_distribution",
            installer="customer",
            values=True,
            loss=True,
            requests={"package": "interest"},
            why="Both sites checked.",
        )
        act(
            "morgan",
            "decide",
            line="package",
            action="refer",
            recipient="riley",
            why="Above my authority.",
            manual="Review based on source documents.",
        )
        act("riley", "accept", line="package", why="I will review both sites.")
        decided = act(
            "riley",
            "decide",
            action="quote",
            line="package",
            why="All checks complete.",
            manual="Reviewed the original documents.",
        )
        sent = act("morgan", "respond", line="package", operation="private-op")
        self.assertTrue(sent["complete"])
        self.post("/api/start", {"actor": "alex"})
        with patch.object(
            copilot,
            "execute",
            return_value=(
                uuid4().hex,
                {"supported": False, "reason": "insufficient", "answer": ""},
            ),
        ) as run:
            self.post(
                path + "/copilot",
                {
                    **self.base,
                    "actor": "alex",
                    "snapshot": sent["state"]["snapshot"],
                    "question": "Who decided and what was sent?",
                },
            )
        packet = run.call_args.args[0]
        sources = {s["id"]: s["text"] for s in packet["sources"]}
        self.assertIn("Inspect the decision record", sources["work"])
        self.assertIn(
            "Current assignment: Decision inspection pending.", sources["work"]
        )
        self.assertIn("My work → To inspect", sources["work"])
        self.assertIn("Shared submissions → Completed", sources["work"])
        self.assertIn("quote by Riley Cooper", sources["work"])
        review_id = reviewed["state"]["review"]["sequence"]
        decision_id = decided["state"]["decisions"]["package"]["sequence"]
        self.assertIn("Both sites checked.", sources[f"event-{review_id}"])
        self.assertIn(
            "Reviewed the original documents.", sources[f"event-{decision_id}"]
        )
        self.assertIn("All checks complete.", sources[f"event-{decision_id}"])
        text = "\n".join(sources.values())
        self.assertIn(sent["deliveries"][0]["payload"]["text"], text)
        self.assertIn("verified usd: $12,000,000", text)
        for private in ["private-op", "policy id", *sent["state"]["snapshot"][:2]]:
            self.assertNotIn(private, json.dumps(packet))

    def test_visible_progress_scoped_and_cleaned_up(self):
        job = str(uuid4())
        path = FILE + "/copilot/progress/" + job

        def run(packet, report):
            report("studio")
            self.assertEqual(self.c.get(path).json["stages"], ["evidence", "studio"])
            self.assertEqual(
                self.c.get(path.replace("RWB-841", "NCP-204")).json["stages"], []
            )
            return str(uuid4()), {
                "supported": False,
                "answer": "",
                "reason": "insufficient",
            }

        with patch("src.copilot.execute", side_effect=run):
            self.assertEqual(self.ask(job=job)["stages"], ["evidence", "studio"])
        self.assertEqual(self.c.get(path).json["stages"], [])
        self.ask(409, job="bad")
