"""Contrastive evidence probes, with no dependency on samples or Studio access."""

import json
import os
from unittest import TestCase
from unittest.mock import patch

from src import copilot, studio


class EvidenceBinding(TestCase):
    def accepts(self, statement, evidence):
        sources = [{"id": key, "text": text} for key, text, _ in evidence]
        citations = [
            {"id": key, "quote": quote or text} for key, text, quote in evidence
        ]
        result = copilot.guard(
            {
                "run_ref": "test",
                "question_input": json.dumps(
                    {"question": "What happened?", "sources": sources}
                ),
            },
            {"status": "supported", "explanation": statement, "citations": citations},
        )
        if not result["supported"]:
            self.assertEqual(result["answer"], "")
            self.assertNotEqual(result["reason"], "invalid")
        return result["supported"]

    def test_bind_amount_to_claim_and_label(self):
        sources = [
            (
                "r1-a2-p1-loss-1",
                "Claim W-901 paid $200, outstanding $400, incurred $600.",
                None,
            ),
            (
                "r1-a2-p1-loss-2",
                "Claim W-902 paid $400, outstanding $500, incurred $900.",
                None,
            ),
        ]
        self.assertTrue(self.accepts("Claim W-901 paid $200.", sources))
        self.assertFalse(self.accepts("Claim W-901 paid $400.", sources))
        self.assertFalse(self.accepts("Claim W-901 incurred $900.", sources))

    def test_require_the_decision_action_and_line(self):
        event = (
            "kind: decision\naction: quote\nline: property\nreason: GL review pending."
        )
        sources = [("event-16", event, "action: quote")]
        self.assertTrue(self.accepts("Property was quoted.", sources))
        self.assertFalse(self.accepts("GL was quoted.", sources))
        self.assertFalse(self.accepts("Property was declined.", sources))
        self.assertFalse(
            self.accepts(
                "Property was quoted.",
                [("event-16", event.replace("decision", "review"), "action: quote")],
            )
        )
        self.assertFalse(
            self.accepts(
                "GL was declined.",
                [
                    (
                        "event-16",
                        event + "\naction: decline\nline: gl",
                        "action: decline",
                    )
                ],
            )
        )

    def test_mail_direction_and_future(self):
        outgoing = [
            ("event-42", "Message sent to the broker in the simulated mailbox.", None)
        ]
        inbound = [
            ("event-43", "The broker replied with a new submission revision.", None)
        ]
        self.assertTrue(self.accepts("A message was sent to the broker.", outgoing))
        self.assertFalse(self.accepts("The broker has replied.", outgoing))
        self.assertTrue(self.accepts("The broker has replied.", inbound))
        self.assertFalse(self.accepts("A message was sent to the broker.", inbound))
        self.assertFalse(
            self.accepts(
                "A message was sent to the broker.",
                [("work", "A message will be sent to the broker.", None)],
            )
        )

    def test_older_thread_turns_by_position_and_elliptical_followup(self):
        prior = [
            {
                "question": q,
                "at_event": 5,
                "revision": 1,
                "response": {"supported": False, "explanation": "never leak"},
            }
            for q in ["Who inspects the roof?"]
            + ["Check the deductible"] * 10
            + [
                "Roof inspection before renewal?",
                "Does packaging matter?",
                "How large is the site?",
            ]
        ]
        for q, expected in [
            ("What was question #2?", "Does packaging matter?"),
            ("Did they do it?", "Roof inspection before renewal?"),
        ]:
            seen = copilot._conversation(
                None, ["ws", "case", "guide", 2, 6], "reviewer", prior, q
            )
            self.assertIn(expected, [x["question"] for x in seen])
            self.assertTrue(
                all("Earlier status" in x["context"] and not x["answer"] for x in seen)
            )
            self.assertLessEqual(len(seen), 11)

    def test_transport_modes_block_execution_before_key_lookup(self):
        modes = ("TARNFIELD_OFFLINE", "TARNFIELD_CONFIG_ONLY", "TARNFIELD_REHEARSAL")
        for mode in modes:
            with (
                self.subTest(mode=mode),
                patch.dict(os.environ, {key: str(int(mode == key)) for key in modes}),
                patch.object(studio, "build_opener") as network,
            ):
                with self.assertRaises(RuntimeError):
                    studio.execute_checked("workflow", {"trigger": {}})
                network.assert_not_called()
