"""Separate managed agent and recommendation checks for the existing draft."""

import json
from copy import deepcopy
from urllib.parse import quote

from . import studio

NAME = "Tarnfield | Underwriting Preparer"
SCHEMA = json.loads((studio.FILES / "preparer.schema.json").read_text())


def config():
    base = studio.config()
    base.update(
        {
            "name": NAME,
            "agent_role": "Commercial underwriting assistant for Tarnfield",
            "agent_goal": "Prepare a sourced, non-binding handoff for a human assistant and underwriter.",
            "description": "Review checked evidence and suggest next steps. Synthetic submissions only.",
            "agent_instructions": (studio.FILES / "preparer.md").read_text(),
            "model": "gpt-5.4",
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "tarnfield_preparer",
                    "strict": True,
                    "schema": SCHEMA,
                },
            },
        }
    )
    return base


def find(agents, *, create=False):
    matches = [a for a in agents if a.get("name") == NAME]
    if not matches and create:
        studio.request("/v3/agents/", config())
        inventory = studio.request("/v3/agents/")
        if isinstance(inventory, dict):
            inventory = inventory.get("agents", inventory.get("data"))
        return find(inventory)
    if len(matches) != 1:
        raise ValueError("Expected exactly one Underwriting Preparer")
    agent = matches[0]
    if any(agent.get(k) != v for k, v in config().items()) or any(
        agent.get(k) for k in ("tool", "mcp_resources", "a2a_tools")
    ):
        raise ValueError("Check Preparer configuration")
    return agent["_id"]


def graph(reader_id, preparer_id):
    base = studio.checked_graph(reader_id)
    if reader_id == preparer_id:
        raise ValueError("Two distinct agent configurations required")
    nodes = base["nodes"]
    edge = base["connections"]
    # Retain the existing evidence rejection edge.
    nodes[4].update(
        name="Prepare brief",
        type="lyzr-nodes-base.lyzr.agent",
        parameters={
            "agent_id": preparer_id,
            "memoryScope": "none",
            "prompt": "={{ $json.preparer_input }}",
        },
    )
    edge["Can prepare brief"]["main"][0][0]["node"] = "Prepare brief"

    def add(idx, name, x, y, template):
        obj = deepcopy(template)
        obj.update(
            id=f"af151000-2c6b-4413-94de-6710000000{idx:02}", name=name, position=[x, y]
        )
        nodes.append(obj)
        return obj["parameters"]

    script = add(7, "Check recommendations", 1480, 110, nodes[2])
    script["jsCode"] = (
        studio.validator("recommendation.js")
        + "\nreviewAdvice($('Check evidence').json, $json.output, "
        + json.dumps(SCHEMA, separators=(",", ":"))
        + ")"
    )
    route = add(8, "Ready for human review", 1760, 110, nodes[3])
    conditions = route["conditions"]["conditions"]
    conditions[0]["leftValue"] = "ready"
    conditions[1]["leftValue"] = "handoff"
    add(9, "Human review", 2040, 0, nodes[5])
    add(10, "Withhold recommendations", 2040, 240, nodes[5])
    for src, targets in [
        ("Prepare brief", ["Check recommendations"]),
        ("Check recommendations", ["Ready for human review"]),
        ("Ready for human review", ["Human review", "Withhold recommendations"]),
    ]:
        edge[src] = {
            "main": [[{"node": name, "type": "main", "index": 0}] for name in targets]
        }
    return base


def install(*, create=False):
    """Upgrade only the known test draft, preserving both configurations."""
    flow_id = studio.provision(allow_create=create)
    path = "/api/workflows/" + quote(flow_id, safe="")
    current = studio.request(path)
    if (
        current.get("flow_id") != flow_id
        or current.get("flow_name") != studio.FLOW
        or current.get("is_owner") is not True
        or current.get("is_locked")
    ):
        raise ValueError("Check owner and workflow state")
    reader = current["flow_data"]["nodes"][1]["parameters"]["agent_id"]
    agents = studio.request("/v3/agents/")
    if isinstance(agents, dict):
        agents = agents.get("agents", agents.get("data"))
    preparer_id = find(agents, create=create)
    target = graph(reader, preparer_id)
    if current["flow_data"] == target:
        return flow_id
    if current["flow_data"] not in (
        studio.checked_graph(reader),
        studio.reader_graph(reader),
    ):
        raise ValueError("Unexpected workflow graph")
    validation = studio.request("/api/workflows/validate", {"flow_data": target})
    if validation.get("ok") is not True or validation.get("issues") != []:
        raise ValueError("Check graph validation")
    if studio.request(path) != current:
        raise ValueError("Draft changed")
    result = studio.request(
        path,
        {
            "flow_id": flow_id,
            "flow_name": studio.FLOW,
            "flow_data": target,
            "version": current["version"],
        },
        method="PUT",
    )
    if result.get("issues") or studio.request(path)["flow_data"] != target:
        raise ValueError("Inspect updated draft")
    return flow_id


def replay(gate, output):
    from .checks import run_check

    return run_check("recommendation.js", "reviewAdvice", SCHEMA, gate, output)


def verify_advice(nodes, gate):
    """Accept only the recorded branch, with the exact local advisory checks."""
    evidence_nodes = {
        "Submission",
        "Read evidence",
        "Check evidence",
        "Can prepare brief",
    }
    if gate["can_prepare"] is not True:
        if set(nodes) != evidence_nodes | {"Review required"}:
            raise ValueError("Preparer cannot run after evidence failure")
        return {
            "ready": False,
            "reason": gate["reason"],
            "handoff": "",
            "run_ref": gate["run_ref"],
        }

    def one(name):
        ports = nodes.get(name, {})
        if set(ports) != {"0"} or len(ports["0"]) != 1:
            raise ValueError("Expected one " + name)
        return ports["0"][0]

    agent = one("Prepare brief")
    if agent.get("status") != "completed" or any(
        agent.get(k) != v for k, v in gate.items()
    ):
        raise ValueError("Unexpected Preparer input")
    expected = replay(gate, agent["output"])
    result = one("Check recommendations")
    target = "Human review" if expected["ready"] else "Withhold recommendations"
    if set(nodes) != evidence_nodes | {
        "Prepare brief",
        "Check recommendations",
        "Ready for human review",
        target,
    }:
        raise ValueError("Unexpected advisory nodes")
    if one(target) != result or nodes.get("Ready for human review") != {
        "0": [result] if expected["ready"] else [],
        "1": [] if expected["ready"] else [result],
    }:
        raise ValueError("Unexpected advisory routing")

    # Studio may reorder object keys between two agent calls.
    def canonical(obj):
        copy = dict(obj)
        if copy.get("handoff"):
            copy["handoff"] = json.loads(copy["handoff"])
        return json.dumps(copy, sort_keys=True)

    if canonical(result) != canonical(expected):
        raise ValueError("Altered recommendation")
    return expected
