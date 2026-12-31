"""Independent, read-only second pass on live outputs, before publication."""

import json
import secrets
from time import monotonic, sleep
from urllib.parse import quote

from jsonschema import Draft202012Validator

from . import studio

NAME = "Tarnfield | Evidence Reviewer"
FLOW = "Tarnfield | Verify cited statements"
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["reviews"],
    "properties": {
        "reviews": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["key", "verdict", "clause", "explanation", "source_id"],
                "properties": {
                    "key": {"type": "string"},
                    "clause": {"type": "string"},
                    "explanation": {"type": "string"},
                    "source_id": {"type": "string"},
                    "verdict": {
                        "type": "string",
                        "enum": ["supported", "contradicted", "unsupported", "unsafe"],
                    },
                },
            },
        }
    },
}


def config():
    data = studio.config()
    data.update(
        name=NAME,
        description="Check cited statements against the supplied submission. No decisions or tools.",
        agent_role="Independent evidence reviewer",
        agent_goal="Reject unsupported or unsafe statements.",
        agent_instructions=(studio.FILES / "reviewer.md").read_text(),
        model="gpt-5.4",
    )
    data["response_format"]["json_schema"].update(name="evidence_review", schema=SCHEMA)
    return data


def graph(agent):
    g = studio.reader_graph(agent)
    g["name"] = FLOW
    g["nodes"][1]["parameters"]["prompt"] = "={{ $json.review_input }}"
    return g


def provision(*, create=False):
    agents, flows = studio.inventory()
    matches = [a for a in agents if a.get("name") == NAME]
    drafts = [f for f in flows if f.get("flow_name") == FLOW]
    if not matches and not drafts and create is True:
        studio.request("/v3/agents/", config())
        return provision(create="flow")
    if len(matches) != 1:
        raise ValueError("Check reviewer inventory")
    a = matches[0]
    if (
        not a.get("is_active")
        or any(a.get(k) != v for k, v in config().items())
        or any(a.get(k) for k in ("tool", "mcp_resources", "a2a_tools"))
    ):
        raise ValueError("Reviewer changed")
    target = graph(a["_id"])
    if create and not drafts:
        result = studio.request("/api/workflows/validate", {"flow_data": target})
        if result.get("ok") is not True or result.get("issues"):
            raise ValueError("Invalid reviewer flow")
        studio.request("/api/workflows", {"flow_name": FLOW, "flow_data": target})
        return provision()
    if len(drafts) != 1:
        raise ValueError("Check reviewer flow inventory")
    fid = drafts[0]["flow_id"]
    saved = studio.request("/api/workflows/" + quote(fid, safe=""))
    if saved.get("flow_name") != FLOW or saved.get("flow_data") != target:
        raise ValueError("Reviewer flow changed")
    return fid


def verify(trigger, rid, result):
    if (
        not rid
        or result.get("status") not in ("completed", "success")
        or result.get("execution_id") != rid
    ):
        raise ValueError("Review incomplete")
    nodes = result["node_outputs"]
    node = nodes["Read evidence"]["0"][0]
    if (
        nodes != {"Submission": {"0": [trigger]}, "Read evidence": {"0": [node]}}
        or node.get("status") != "completed"
        or any(node.get(k) != v for k, v in trigger.items())
    ):
        raise ValueError("Wrong review input")
    out = node["output"]
    if isinstance(out, str):
        out = json.loads(out)
    if not Draft202012Validator(SCHEMA).is_valid(out):
        raise ValueError("Invalid verdict")
    packet = json.loads(trigger["review_input"])
    keys = [r["key"] for r in out["reviews"]]
    if (
        not keys
        or len(set(keys)) != len(keys)
        or keys != [r["key"] for r in packet["targets"]]
    ):
        raise ValueError("Review coverage mismatch")
    sources = packet.get("evidence", packet).get("sources", [])
    ids = {s.get("source_id", s.get("id")) for s in sources}
    for row, target in zip(out["reviews"], packet["targets"]):
        clause = row["clause"]
        source = row["source_id"]
        explanation = row["explanation"]
        if row["verdict"] == "supported":
            if clause or explanation or source:
                raise ValueError("Conflicting verdict")
            continue
        statement = target.get("statement", "")
        parts = (
            [statement]
            if isinstance(statement, str)
            else [statement.get("explanation", "")]
            if target["key"] == "answer"
            else [statement.get(k, "") for k in ("reason", "next_step")]
        )
        if (
            not clause.strip()
            or len(clause) > 500
            or not any(clause in s for s in parts)
            or not explanation.strip()
            or len(explanation) > 480
            or (source and source not in ids)
        ):
            raise ValueError("Unattributed review explanation")
    return {
        "execution": rid,
        "release": studio.release_id(config(), graph("reviewer")),
        "model": config()["model"],
        "reviews": out["reviews"],
        "accepted": all(r["verdict"] == "supported" for r in out["reviews"]),
    }


def evaluate(packet, timeout=90):
    trigger = {
        "run_ref": secrets.token_urlsafe(24),
        "review_input": json.dumps(packet, separators=(",", ":")),
    }
    rid = studio.execute_checked(provision(), {"trigger": trigger})
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        result = studio.request("/api/executions/" + quote(rid, safe=""))
        if result.get("status") in ("pending", "running", "queued"):
            sleep(2)
        else:
            studio.check_capacity(result)
            return verify(trigger, rid, result)
    raise TimeoutError("Independent review incomplete")


def adjudicate(packet):
    try:
        return evaluate(packet)
    except studio.CapacityError:
        return {"accepted": False, "reviews": [], "reason": "credits_exhausted"}
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
    ):
        # Review failure must never restore an unverified recommendation.
        return {"accepted": False, "reviews": [], "reason": "review_unavailable"}


def advice_packet(prepared, result):
    draft = json.loads(result["handoff"])
    targets = [
        {"key": f"finding-{i}", "statement": f} for i, f in enumerate(draft["findings"])
    ]
    if draft["unsent_broker_question"]:
        targets.append(
            {
                "key": "question",
                "statement": draft["unsent_broker_question"],
                "source_ids": sorted(
                    {
                        s
                        for f in draft["findings"]
                        if f["suggestion"] == "clarify"
                        for s in f["source_ids"]
                    }
                ),
            }
        )
    return {
        "targets": targets,
        "checks": draft["checks"],
        "evidence": json.loads(prepared["trigger"]["reader_input"]),
    }


def advice(prepared, result):
    return adjudicate(advice_packet(prepared, result))


def supported_findings(nodes, result, verdict):
    """Return read-only evidence for a partial review, never a decision handoff."""
    from . import preparer

    if not verdict.get("execution") or verdict.get("accepted") is not False:
        return []
    original = json.loads(result["handoff"])
    findings = original["findings"]
    keys = [f"finding-{i}" for i in range(len(findings))]
    if original["unsent_broker_question"]:
        keys.append("question")
    reviews = verdict["reviews"]
    if [r["key"] for r in reviews] != keys or any(
        r["verdict"] not in {"supported", "unsupported"} for r in reviews
    ):
        return []
    # A failed question, clarification, hold or mandatory exception may
    # change what is safe to do. Only omit unsupported routine checks.
    keep = []
    for i, finding in enumerate(findings):
        if reviews[i]["verdict"] == "supported":
            keep.append(i)
        elif finding["suggestion"] != "verify_evidence":
            return []
    if (
        len(keep) == len(findings)
        or reviews[-1]["key"] == "question"
        and reviews[-1]["verdict"] != "supported"
    ):
        return []
    gate = nodes["Check evidence"]["0"][0]
    draft = nodes["Prepare brief"]["0"][0]["output"]
    if isinstance(draft, str):
        draft = json.loads(draft)
    subset = dict(draft, findings=[draft["findings"][i] for i in keep])
    # Replay the full enforceable contract, including both roles, source
    # bindings, referral grounds and the link to any clarification.
    checked = preparer.replay(gate, subset)
    if not checked["ready"]:
        return []
    expected = dict(original, findings=[findings[i] for i in keep])
    if json.loads(checked["handoff"]) != expected:
        return []
    return expected["findings"]


def answer(packet, result):
    if not result["supported"]:
        return result
    verdict = adjudicate(
        {
            "question": packet["question"],
            "sources": packet["sources"],
            "targets": [{"key": "answer", "statement": result["answer"]}],
        }
    )
    if not verdict["accepted"]:
        result = dict(
            result,
            supported=False,
            answer="",
            reason=verdict.get("reason", "unsupported_meaning"),
        )
    return dict(result, independent_review=verdict)
