"""Run the actual SuperFlow code locally on synthetic documents and hostile outputs."""

import json
from copy import deepcopy
from datetime import date
from unittest import TestCase
from uuid import uuid4

from src import checks, studio
from src.rules import ROOT
from src.store import Store, connect, initialize


def synthetic_read(trigger):
    """Fabricate a controlled observation set for regression testing only."""
    sources = json.loads(trigger["reader_input"])["sources"]
    out = {"sources": [], "observations": [], "questions": []}
    for s in sources:
        key = s["source_id"]
        kind = s["kind"]
        out["sources"].append(
            {
                "source_id": key,
                "state": "unreadable" if kind == "unreadable" else "read",
                "issue": "",
            }
        )
        if kind == "row":
            r = s["values"]
            value = f"Site {r['site']} / Building {r['building']} / {r['address']} / {r['construction']} / sprinklered {r['sprinklered']} / building USD {r['building_usd']} / contents USD {r['contents_usd']}".replace(
                "None", "missing"
            )
        elif kind == "page" and "Claim P-0038" in s["text"]:
            value = "P-0038 closed paid 42000 outstanding 0 incurred 42000"
        elif kind in ("email", "page"):
            value = s["text"].splitlines()[0]
        else:
            continue
        out["observations"].append(
            {
                "id": key,
                "field": "building" if kind == "row" else kind,
                "value": value,
                "subject": key,
                "source_refs": [key],
                "scope": "both",
                "state": "stated",
                "unit": "USD" if kind == "row" else "",
                "as_of": "",
            }
        )
        if kind == "page" and "Claim P-0038" in s["text"]:
            out["observations"].append(
                out["observations"][-1]
                | {
                    "id": key + "-claim2",
                    "value": "G-0097 open paid 8000 outstanding 32000 incurred 40000",
                }
            )
    return out


def execution(t, reader):
    result = checks.replay(t, reader)
    yes = result["can_prepare"]
    nodes = {
        "Submission": {"0": [t]},
        "Read evidence": {"0": [t | {"status": "completed", "output": reader}]},
        "Check evidence": {"0": [result]},
        "Can prepare brief": {
            "0": [result] if yes else [],
            "1": [] if yes else [result],
        },
        "Ready for preparation" if yes else "Review required": {"0": [result]},
    }
    return {"execution_id": "run", "status": "success", "node_outputs": nodes}


class CheckBoundary(TestCase):
    def setUp(self):
        db = connect()
        self.addCleanup(db.close)
        db.execute("BEGIN")
        self.addCleanup(db.execute, "ROLLBACK")
        initialize(db)
        self.store = Store(db, "gate-" + str(uuid4()))

    def load(self, ref="RWB-841"):
        self.folder = ROOT / "samples-v4" / ref
        self.case, self.rev = self.store.ingest(
            (self.folder / "broker.eml").read_bytes()
        )
        self.prepared = checks.prepare(self.store, self.case, self.rev)
        self.t = self.prepared["trigger"]
        self.read = synthetic_read(self.t)
        return json.loads(self.t["checks"])

    def amend(self, name):
        self.case, self.rev = self.store.ingest(
            (self.folder / "replies" / (name + ".eml")).read_bytes(),
            case=self.case,
            expected=self.rev,
            confirmed=True,
        )

    def test_incomplete_can_prepare_but_cannot_clear(self):
        c = self.load()
        s = c["schedules"]["r1-a2"]
        self.assertEqual(
            (s["sites"], s["buildings"], s["subtotal_usd"]), (4, 5, "18500000")
        )
        self.assertEqual(s["city_differences"], ["Canton"])
        self.assertEqual(s["if_subtotal_confirmed"], "at_least_senior")
        self.assertEqual(c["authority"]["verified_amount_band"], "unresolved")
        self.assertEqual(c["claims"][1]["scope"], "gl")
        self.assertEqual(c["claims"][1]["check"], "reconciled")
        self.assertTrue(checks.replay(self.t, self.read)["can_prepare"])

    def test_claim_and_source_tampering(self):
        self.load()
        for key, value, reason in [
            (
                "r1-a2-Locations!A3:G3",
                "10 Alder Way, Dayton OH building USD 3000001 contents USD 1000000",
                "row_amount_mismatch",
            ),
            ("r1-a3-p1", "All claims closed", "missing_claim"),
            ("r1-a3-p1", "G-0097 open USD 39000", "claim_amount_mismatch"),
            ("r1-a3-p1", "G-0097 closed USD 40000", "claim_status_mismatch"),
            ("r1-email", "Estimated cost EUR 600", "unsupported_currency"),
        ]:
            out = deepcopy(self.read)
            next(i for i in out["observations"] if i["id"] == key)["value"] = value
            rejected = checks.replay(self.t, out)
            self.assertEqual(rejected["reason"], reason)
            self.assertFalse(rejected["can_prepare"])
            self.assertFalse(rejected["brief_input"])

    def test_bad_manifest_or_invented_authority(self):
        self.load("NCP-215")
        for invalid in [
            None,
            "not JSON",
            self.read | {"authority": "cuo"},
            self.read | {"sources": []},
            self.read | {"observations": []},
        ]:
            self.assertFalse(checks.replay(self.t, invalid)["can_prepare"])
        for ids in [["fake"], ["r1-email", "r1-email"]]:
            self.read["observations"][0]["source_refs"] = ids
            self.assertEqual(
                checks.replay(self.t, self.read)["reason"], "invalid_reference"
            )

    def test_independent_schedules_even_on_explicit_reply(self):
        self.load()
        self.amend("alternative")
        t = checks.prepare(self.store, self.case, 2)["trigger"]
        c = json.loads(t["checks"])
        self.assertIsNone(c["active_schedule_candidate"])
        self.assertEqual([s["sites"] for s in c["schedules"].values()], [4, 5])
        self.assertTrue(checks.replay(t, synthetic_read(t))["can_prepare"])

    def test_stale_and_wrong_branch(self):
        self.load()
        d = execution(self.t, self.read)

        def verify(e):
            return checks.verify(self.store, self.prepared, "run", e)

        self.assertTrue(verify(d)["can_prepare"])
        for bad in [d | {"status": "failed"}, d | {"execution_id": "other"}]:
            with self.assertRaises(ValueError):
                verify(bad)
        tampered = deepcopy(d)
        tampered["node_outputs"]["Ready for preparation"]["0"][0]["brief_input"] = "{}"
        with self.assertRaises(ValueError):
            verify(tampered)
        wrong = deepcopy(d)
        wrong["node_outputs"]["Review required"] = {"0": []}
        with self.assertRaises(ValueError):
            verify(wrong)
        self.amend("unclear")
        with self.assertRaises(ValueError):
            verify(d)

    def test_same_revision_changed_history(self):
        self.load()
        d = execution(self.t, self.read)
        self.store._event(self.case, self.rev, "review", "sarah", {})
        with self.assertRaises(ValueError):
            checks.verify(self.store, self.prepared, "run", d)

    def test_human_review_changes_band_never_grants_decision(self):
        for ref, band in [
            ("NCP-215", "underwriter"),
            ("NCP-204", "senior"),
            ("RWB-925", "cuo"),
            ("BAS-417", "underwriter"),
        ]:
            c = self.load(ref)
            rows = next(iter(c["schedules"].values()))["rows"]
            review = {
                "snapshot": self.prepared["snapshot"],
                "values_verified": True,
                "inventory": [[r["address"], r["building"]] for r in rows],
                "installer": "subcontract" if ref == "BAS-417" else "none",
            }
            t = checks.prepare(self.store, self.case, 1, review=review)["trigger"]
            auth = json.loads(t["checks"])["authority"]
            self.assertEqual(auth["verified_amount_band"], band)
            self.assertEqual(auth["decision"], "human_only")
            self.assertEqual(bool(auth["referral_grounds"]), ref == "BAS-417")
            self.assertNotIn("values_verified", t["reader_input"])

    def test_loss_history_and_exceptions(self):
        for ref, rule in [
            ("ME-112", "G2"),
            ("ME-115", "P1"),
            ("RWB-906", "C1"),
            ("NCP-207", "D1"),
        ]:
            c = self.load(ref)
            self.assertIn(rule, [i["rule"] for i in c["issues"]])
            if ref == "ME-112":
                self.assertTrue(c["authority"]["referral_grounds"])
                i = next(i for i in self.read["sources"] if i["state"] == "unreadable")
                i["state"] = "read"
                self.assertEqual(
                    checks.replay(self.t, self.read)["reason"], "check_source_access"
                )
            if ref == "NCP-207":
                self.assertIn("stale_issue", [i["reason"] for i in c["issues"]])
        with self.assertRaises(ValueError):
            checks.prepare(self.store, self.case, 1, as_of=date(2027, 1, 1))

    def test_no_side_effects_or_shared_memory(self):
        graph = studio.checked_graph("reader")
        self.assertEqual(len(graph["nodes"]), 6)
        self.assertEqual(graph["nodes"][1]["parameters"]["memoryScope"], "none")
        self.assertEqual(graph["nodes"][3]["parameters"]["evaluationMode"], "rules")
        self.assertEqual(
            [
                branch[0]["node"]
                for branch in graph["connections"]["Can prepare brief"]["main"]
            ],
            ["Ready for preparation", "Review required"],
        )

    def test_wrong_applicant(self):
        self.load()
        packet = json.loads(self.t["reader_input"])
        page = next(i for i in packet["sources"] if i["source_id"] == "r1-a3-p1")
        page["text"] = page["text"].replace("Elmstead", "Other Elmstead")
        self.assertFalse(checks._identity(packet))

    def test_clarification_is_allowed_with_all_rows_and_uncertain_reply(self):
        self.load()
        self.amend("unclear")
        t = checks.prepare(self.store, self.case, 2)["trigger"]
        reader = synthetic_read(t)
        reader["questions"] = [
            {
                "topic": "Which schedule is final?",
                "observation_ids": ["r2-email"],
                "prior_question_id": "",
                "evidence_of_answer": "unclear",
            }
        ]
        brief = json.loads(checks.replay(t, reader)["brief_input"])
        self.assertIn("clarify", brief["allowed_suggestions"])
        self.assertIsNone(brief["checks"]["active_schedule_candidate"])
        self.assertEqual(
            brief["checks"]["authority"]["verified_amount_band"], "unresolved"
        )
        reader["observations"].pop()
        self.assertEqual(checks.replay(t, reader)["reason"], "missing_row")

    def test_manual_branch_retains_no_advice(self):
        self.load()
        d = execution(self.t, self.read | {"decision": "decline"})
        result = checks.verify(self.store, self.prepared, "run", d)
        self.assertFalse(result["can_prepare"])
        self.assertEqual(result["brief_input"], "")

    def test_replacement_keeps_open_claim_and_referral_grounds(self):
        original = self.load("ME-112")
        self.assertFalse(original["claims"])
        self.amend("resend")
        t = checks.prepare(self.store, self.case, self.rev)["trigger"]
        c = json.loads(t["checks"])
        self.assertEqual(
            c["claims"],
            [
                {
                    "source": "r2-a1-p1",
                    "scope": "gl",
                    "claim": "GL-772",
                    "status": "Open",
                    "paid": 5000,
                    "outstanding": 15000,
                    "incurred": 20000,
                    "check": "reconciled",
                }
            ],
        )
        self.assertEqual(len(c["authority"]["referral_grounds"]), 3)
        self.assertTrue(
            any(i["scope"] == "gl" and "GL-772" in i["reason"] for i in c["issues"])
        )
        out = synthetic_read(t)
        item = next(i for i in out["observations"] if i["id"] == "r2-a1-p1")
        self.assertEqual(checks.replay(t, out)["reason"], "missing_claim")
        item["value"] = "GL-772 closed"
        self.assertEqual(checks.replay(t, out)["reason"], "claim_status_mismatch")
        item["value"] = (
            "GL-772 open paid USD 5000 outstanding USD 15000 incurred USD 20000"
        )
        self.assertTrue(checks.replay(t, out)["can_prepare"])
