import json
from unittest import TestCase
from unittest.mock import patch

from src import studio


class ReaderTrial(TestCase):
    def setUp(self):
        self.packet = {
            "sources": [{"source_id": "r1-email", "kind": "email", "text": "Hello"}]
        }
        self.obs = {
            "id": "one",
            "subject": "request",
            "field": "greeting",
            "scope": "request",
            "value": "Hello",
            "unit": "",
            "as_of": "",
            "state": "stated",
            "source_refs": ["r1-email"],
        }
        self.out = {
            "sources": [{"source_id": "r1-email", "state": "read", "issue": ""}],
            "observations": [self.obs],
            "questions": [],
        }

    def test_strict_references(self):
        studio.validate(self.out, self.packet)
        for change in (
            {"sources": []},
            {"observations": [self.obs, self.obs]},
            {"observations": [self.obs | {"source_refs": ["fake"]}]},
            {"decision": "quote"},
            {
                "questions": [
                    {
                        "topic": "coverage",
                        "observation_ids": ["one"],
                        "prior_question_id": "never_sent",
                        "evidence_of_answer": "partial",
                    }
                ]
            },
        ):
            with self.assertRaises(ValueError):
                studio.validate(self.out | change, self.packet)
        self.packet["sources"][0]["kind"] = "unreadable"
        with self.assertRaises(ValueError):
            studio.validate(self.out, self.packet)

    @patch("src.studio.request")
    def test_scoped_draft(self, req):
        req.return_value = {"execution_id": "trial"}
        self.assertEqual(studio.execute("flow", self.packet), "trial")
        self.assertEqual(req.call_args.args[1]["environment"], "test")
        item = {
            "output": self.out,
            "status": "completed",
            "reader_input": json.dumps(self.packet),
        }
        req.return_value = {
            "execution_id": "trial",
            "status": "success",
            "node_outputs": {"Read evidence": {"0": [item]}},
        }
        self.assertEqual(studio.read_result("trial", self.packet), self.out)
        with self.assertRaises(ValueError):
            studio.read_result("other", self.packet)
        with self.assertRaises(ValueError):
            studio.read_result("trial", {"sources": []})
        item["status"] = "failed"
        with self.assertRaises(ValueError):
            studio.read_result("trial", self.packet)

    @patch("src.studio.request")
    def test_existing_resources_unchanged(self, req):
        reader = studio.config() | {"_id": "test"}
        draft = {
            "flow_name": studio.FLOW,
            "flow_data": studio.reader_graph("test"),
            "flow_id": "example",
        }
        req.side_effect = [[reader], [draft]]
        self.assertEqual(studio.provision(allow_create=False), "example")
        self.assertTrue(all(len(x.args) == 1 for x in req.call_args_list))
        req.side_effect = [[reader | {"tools": ["mail"]}], [draft]]
        with self.assertRaises(ValueError):
            studio.provision()
