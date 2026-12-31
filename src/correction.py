"""One isolated Preparer pass for failed advice. The application owns the merge."""

import json
import secrets
from time import monotonic, sleep
from urllib.parse import quote

from jsonschema import Draft202012Validator

from . import preparer, reviewer, studio

FLOW = "Tarnfield | Correct rejected findings"


def graph(agent):
    flow = studio.reader_graph(agent)
    flow["name"] = FLOW
    flow["nodes"][1]["parameters"]["prompt"] = "={{ $json.correction_input }}"
    return flow


def provision(*, create=False):
    agents, flows = studio.inventory()
    agent = preparer.find(agents)
    if not any(a.get("_id") == agent and a.get("is_active") for a in agents):
        raise ValueError("Inactive Preparer")
    expected = graph(agent)
    drafts = [f for f in flows if f.get("flow_name") == FLOW]
    if not drafts and create:
        check = studio.request("/api/workflows/validate", {"flow_data": expected})
        if check.get("ok") is not True or check.get("issues"):
            raise ValueError("Correction graph rejected")
        studio.request("/api/workflows", {"flow_name": FLOW, "flow_data": expected})
        return provision()
    if len(drafts) != 1:
        raise ValueError("Check correction workflow inventory")
    fid = drafts[0]["flow_id"]
    saved = studio.request("/api/workflows/" + quote(fid, safe=""))
    if saved.get("flow_name") != FLOW or saved.get("flow_data") != expected:
        raise ValueError("Correction graph changed")
    return fid


def verify(trigger, rid, result):
    if (
        not rid
        or result.get("execution_id") != rid
        or result.get("status") not in ("success", "completed")
    ):
        raise ValueError("Invalid correction execution")
    nodes = result["node_outputs"]
    node = nodes["Read evidence"]["0"][0]
    if (
        nodes != {"Submission": {"0": [trigger]}, "Read evidence": {"0": [node]}}
        or node.get("status") != "completed"
        or any(node.get(k) != v for k, v in trigger.items())
    ):
        raise ValueError("Unexpected correction input")
    output = node["output"]
    if isinstance(output, str):
        output = json.loads(output)
    if not Draft202012Validator(preparer.SCHEMA).is_valid(output):
        raise ValueError("Invalid correction format")
    return output


def generate(packet, trace):
    trigger = {
        "run_ref": secrets.token_urlsafe(24),
        "correction_input": json.dumps(packet, separators=(",", ":")),
    }
    rid = studio.execute_checked(provision(), {"trigger": trigger})
    trace["execution"] = rid
    trace["release"] = studio.release_id(preparer.config(), graph("preparer"))
    deadline = monotonic() + 90
    while monotonic() < deadline:
        result = studio.request("/api/executions/" + quote(rid, safe=""))
        if result.get("status") in ("running", "pending", "queued"):
            sleep(2)
        else:
            studio.check_capacity(result)
            return verify(trigger, rid, result)
    raise TimeoutError("Correction timed out")


def merge(nodes, repairs, patch):
    raw = nodes["Prepare brief"]["0"][0]["output"]
    if isinstance(raw, str):
        raw = json.loads(raw)
    findings = list(raw["findings"])
    requested = [r for r in repairs if r["key"] != "question"]
    question = any(r["key"] == "question" for r in repairs)
    if (
        patch["request_source"]
        or patch["request_excerpt"]
        or len(patch["findings"]) != len(requested)
        or bool(patch["broker_question"].strip()) != question
    ):
        raise ValueError("Wrong correction scope")
    for row, new in zip(requested, patch["findings"]):
        i = int(row["key"].split("-")[1])
        old = findings[i]
        if (
            any(
                new[k] != old[k]
                for k in ("scope", "suggestion", "owner_role", "issue_ids")
            )
            or new == old
        ):
            raise ValueError("Correction changed the task or repeated it")
        findings[i] = new
    if question and patch["broker_question"] == raw["broker_question"]:
        raise ValueError("Question unchanged")
    revised = dict(
        raw,
        findings=findings,
        broker_question=patch["broker_question"]
        if question
        else raw["broker_question"],
    )
    return preparer.replay(nodes["Check evidence"]["0"][0], revised)


def review_once(prepared, nodes, original, verdict, *, report=lambda stage: None):
    """Do not retry a failed transport, invalid output, unsafe item or second rejection."""
    if (
        not verdict
        or verdict.get("accepted") is not False
        or not verdict.get("execution")
    ):
        return original, verdict
    packet = reviewer.advice_packet(prepared, original)
    rows = verdict["reviews"]
    if [r["key"] for r in rows] != [t["key"] for t in packet["targets"]] or any(
        r["verdict"] not in ("supported", "unsupported", "contradicted") for r in rows
    ):
        return original, verdict
    repairs = [
        dict(t, feedback=r)
        for t, r in zip(packet.pop("targets"), rows)
        if r["verdict"] != "supported"
    ]
    if not repairs or not all(r["feedback"].get("explanation") for r in repairs):
        return original, verdict
    trace = {"keys": [r["key"] for r in repairs], "status": "review_unavailable"}
    initial = dict(verdict, correction=trace)
    try:
        report("correcting")
        patch = generate(dict(packet, mode="correct_rejected", repairs=repairs), trace)
        trace["status"] = "invalid_correction"
        revised = merge(nodes, repairs, patch)
        if not revised["ready"]:
            trace["reason"] = revised["reason"]
            return original, initial
        follow = reviewer.advice_packet(prepared, revised)
        keys = set(trace["keys"])
        # A clarification's revised citations also change the evidence behind the question.
        if any(
            t["key"] != "question" and t["statement"]["suggestion"] == "clarify"
            for t in repairs
        ):
            keys.add("question")
        follow["targets"] = [t for t in follow["targets"] if t["key"] in keys]
        trace["status"] = "review_unavailable"
        report("rechecking")
        final = reviewer.adjudicate(follow)
        trace["recheck"] = final
        if final.get("reason") == "credits_exhausted":
            raise studio.CapacityError(studio.NO_CREDITS)
        if not final.get("execution") or [r["key"] for r in final["reviews"]] != [
            t["key"] for t in follow["targets"]
        ]:
            return original, initial
        if final["accepted"] is not True or any(
            r["verdict"] != "supported" for r in final["reviews"]
        ):
            trace["status"] = "withheld"
            return original, initial
        trace["status"] = "accepted"
        trace["original_reviews"] = rows
        updated = {r["key"]: r for r in final["reviews"]}
        return revised, dict(
            initial, accepted=True, reviews=[updated.get(r["key"], r) for r in rows]
        )
    except studio.CapacityError:
        trace["status"] = "credits_exhausted"
        return original, dict(initial, reason="credits_exhausted")
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
    ):
        return original, initial
