"""Isolated Lyzr Studio and SuperFlow development adapter. Only the known development graph may be upgraded."""

import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "agents"
AGENT = "Tarnfield | Submission Reader"
FLOW = "Tarnfield | Prepare one submission"
SCHEMA = json.loads((FILES / "reader.schema.json").read_text())


NO_CREDITS = "No credits available to run the agent."


class CapacityError(RuntimeError):
    """Provider explicitly declined execution for lack of capacity."""


def check_capacity(result):
    if result.get("status") != "failed":
        return
    # Only examine provider error fields. Document and agent text are untrusted.
    error = " ".join(
        str(result.get(k, "")) for k in ("errors", "error", "message")
    ).lower()
    if any(
        marker in error
        for marker in (
            "credits exhausted",
            "insufficient credits",
            "no credits available",
            "out of credits",
        )
    ):
        raise CapacityError(NO_CREDITS)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(path, body=None, *, method=None):
    if os.getenv("TARNFIELD_OFFLINE") == "1" or os.getenv("TARNFIELD_REHEARSAL") == "1":
        raise RuntimeError("Studio network access is disabled.")
    if (
        path.split("?")[0].rstrip("/") == "/api/workflows/execute"
        and os.getenv("TARNFIELD_CONFIG_ONLY") == "1"
    ):
        raise RuntimeError("Only Studio configuration checks are enabled.")
    if os.getenv("TARNFIELD_HOSTED") == "1":
        if path == "/api/workflows/execute":
            from .jobs import reserve

            reserve()
        elif body is not None or method not in (None, "GET"):
            raise RuntimeError("Hosted Studio configuration is read-only")
    key = os.environ.get("LYZR_API_KEY", "").strip()
    if not key:
        file = ROOT / ".local/lyzr.key"
        if file.is_symlink() or not file.is_file() or file.stat().st_mode & 0o077:
            raise RuntimeError("Use scripts/lyzr login")
        key = file.read_text().strip()
    if not key or not key.isascii() or any(not 33 <= ord(c) <= 126 for c in key):
        raise RuntimeError("Invalid Studio credential")
    host = "inference" if path.startswith("/api/") else "agent-prod"
    req = Request(
        f"https://{host}.studio.lyzr.ai" + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "x-api-key": key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with build_opener(NoRedirect()).open(req, timeout=35) as resp:
            return json.load(resp)
    except HTTPError as e:
        if e.code == 402:
            raise CapacityError(NO_CREDITS) from None
        raise RuntimeError(f"Studio request failed (HTTP {e.code})") from None
    except (URLError, OSError, ValueError):
        raise RuntimeError(
            "Studio response unavailable. Check status before retrying."
        ) from None


def config():
    return {
        "name": AGENT,
        "description": "Index one commercial insurance submission for human review. Synthetic exercise.",
        "agent_role": "Read-only submission analyst for Tarnfield Commercial Insurance",
        "agent_goal": "Extract sourced facts, discrepancies and outstanding questions from a single case.",
        "agent_instructions": (FILES / "reader.md").read_text(),
        "model": "gpt-5.4",
        "temperature": 1.0,
        "top_p": 1.0,
        "provider_id": "OpenAI",
        "llm_credential_id": "lyzr_openai",
        "features": [],
        "tools": [],
        "tool_configs": [],
        "managed_agents": [],
        "store_messages": False,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "tarnfield_reader",
                "strict": True,
                "schema": SCHEMA,
            },
        },
    }


def reader_graph(agent_id):
    return {
        "name": FLOW,
        "nodes": [
            {
                "id": "af151000-2c6b-4413-94de-671000000001",
                "name": "Submission",
                "type": "lyzr-nodes-base.trigger",
                "typeVersion": 1,
                "position": [80, 240],
                "parameters": {},
            },
            {
                "id": "af151000-2c6b-4413-94de-671000000002",
                "name": "Read evidence",
                "type": "lyzr-nodes-base.lyzr.agent",
                "typeVersion": 1,
                "position": [360, 240],
                "parameters": {
                    "agent_id": agent_id,
                    "memoryScope": "none",
                    "prompt": "={{ $json.reader_input }}",
                },
            },
        ],
        "connections": {
            "Submission": {
                "main": [[{"node": "Read evidence", "type": "main", "index": 0}]]
            }
        },
        "settings": {},
    }


def release_id(*components):
    """Identify local agent contracts and validation code without retaining credentials."""
    content = json.dumps(components, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(content.encode()).hexdigest()


def inventory():
    """Read independent metadata concurrently. Never cache a prior run's grants."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        agents, flows = pool.map(request, ("/v3/agents/", "/api/workflows"))
    if isinstance(agents, dict):
        agents = agents.get("agents", agents.get("data"))
    if not isinstance(agents, list) or not isinstance(flows, list):
        raise TypeError("Cannot verify workspace inventory")
    return agents, flows


def provision(*, allow_create=False, _created=False, require_full=False):
    """Create missing resources once, never overwrite an existing configuration."""
    agents, flows = inventory()
    matches = [a for a in agents if a.get("name") == AGENT]
    drafts = [f for f in flows if f.get("flow_name") == FLOW]
    if len(matches) > 1 or len(drafts) > 1 or (drafts and not matches):
        raise ValueError("Check for conflicting Studio resources")
    if not matches:
        if not allow_create or _created:
            raise RuntimeError(
                "Reader unavailable. Check Studio before creating a resource."
            )
        request("/v3/agents/", config())
        return provision(allow_create=allow_create, _created=True)
    reader = matches[0]
    expected = config()
    if any(reader.get(k) != v for k, v in expected.items()) or any(
        reader.get(k) for k in ("tool", "a2a_tools", "mcp_resources")
    ):
        raise ValueError("Check stored reader configuration")
    graph = reader_graph(reader["_id"])
    if not drafts:
        if not allow_create:
            raise RuntimeError("SuperFlow draft unavailable")
        created = request("/api/workflows", {"flow_name": FLOW, "flow_data": graph})
        if created.get("issues"):
            raise ValueError("Check SuperFlow validation issues")
        return created["flow_id"]
    if drafts[0].get("flow_data") not in (graph, checked_graph(reader["_id"])):
        from .preparer import find
        from .preparer import graph as full_graph

        if drafts[0].get("flow_data") != full_graph(reader["_id"], find(agents)):
            raise ValueError("Existing graph differs from this trial")
    if require_full:
        if len(drafts[0]["flow_data"]["nodes"]) != 10:
            raise ValueError("Two-agent draft required")
        return drafts[0]["flow_id"], drafts[0]["flow_data"]
    return drafts[0]["flow_id"]


def execute(flow_id, packet):
    data = {
        "workflow_id": flow_id,
        "environment": "test",
        "input": [{"reader_input": json.dumps(packet, separators=(",", ":"))}],
    }
    return request("/api/workflows/execute", data)["execution_id"]


def validate(result, packet):
    if not Draft202012Validator(SCHEMA).is_valid(result):
        raise ValueError("Incorrect reader schema")
    manifest = {s["source_id"]: s for s in packet["sources"]}
    ids = [row["source_id"] for row in result["sources"]]
    if len(ids) != len(manifest) or set(ids) != set(manifest):
        raise ValueError("Missing, duplicate or unknown evidence")
    for row in result["sources"]:
        if (
            manifest[row["source_id"]]["kind"] == "unreadable"
            and row["state"] != "unreadable"
        ):
            raise ValueError("Reader claims access to unreadable evidence")
    obs = set()
    for item in result["observations"]:
        if (
            not item["id"].strip()
            or item["id"] in obs
            or not item["source_refs"]
            or not set(item["source_refs"]) <= manifest.keys()
        ):
            raise ValueError("Invalid observation reference")
        obs.add(item["id"])
    if not obs:
        raise ValueError("No observations")
    prior = {
        s["details"]["operation_id"]
        for s in manifest.values()
        if s["kind"] == "simulated_delivery" and s["details"]["channel"] == "broker"
    }
    for question in result["questions"]:
        if (
            not question["observation_ids"]
            or not set(question["observation_ids"]) <= obs
            or (
                question["prior_question_id"]
                and question["prior_question_id"] not in prior
            )
        ):
            raise ValueError("Invalid question reference")


def read_result(run_id, packet):
    """Check the named SuperFlow node, its input and the output contract before use."""
    from urllib.parse import quote

    data = request("/api/executions/" + quote(run_id, safe=""))
    if data.get("execution_id") != run_id:
        raise ValueError("Unexpected execution")
    status = data.get("status")
    if status in ("running", "pending", "queued"):
        return None
    if status not in ("completed", "success"):
        raise ValueError("SuperFlow execution did not complete")
    outputs = data.get("node_outputs", {}).get("Read evidence", {}).get("0", [])
    if len(outputs) != 1 or outputs[0].get("status") != "completed":
        raise ValueError("Expected one completed Reader output")
    item = outputs[0]
    if json.loads(item.get("reader_input", "null")) != packet:
        raise ValueError("Different submission input")
    result = item.get("output")
    if isinstance(result, str):
        result = json.loads(result)
    validate(result, packet)
    return result


def validator(filename):
    return (FILES / "support.js").read_text() + "\n" + (FILES / filename).read_text()


def code_node():
    """Embed the exact same schema and function used for offline verification."""
    return (
        validator("check.js")
        + "\ncheckEvidence($('Submission').json, $json.output, "
        + json.dumps(SCHEMA, separators=(",", ":"))
        + ")"
    )


def checked_graph(agent_id):
    flow = reader_graph(agent_id)

    def node(index, name, kind, x, y, params):
        flow["nodes"].append(
            {
                "id": f"af151000-2c6b-4413-94de-67100000000{index}",
                "name": name,
                "type": "lyzr-nodes-base." + kind,
                "typeVersion": 1,
                "position": [x, y],
                "parameters": params,
            }
        )

    node(3, "Check evidence", "code", 640, 240, {"jsCode": code_node()})
    node(
        4,
        "Can prepare brief",
        "if",
        920,
        240,
        {
            "evaluationMode": "rules",
            "combineOperation": "and",
            "conditions": {
                "conditions": [
                    {
                        "leftValue": "can_prepare",
                        "leftType": "boolean",
                        "operation": "equals",
                        "rightType": "boolean",
                        "rightValue": True,
                    },
                    {
                        "leftValue": "brief_input",
                        "leftType": "string",
                        "operation": "isNotEmpty",
                        "rightType": "string",
                        "rightValue": "",
                    },
                ]
            },
        },
    )
    node(5, "Ready for preparation", "noOp", 1200, 110, {})
    node(6, "Review required", "noOp", 1200, 380, {})
    for source, targets in [
        ("Read evidence", ["Check evidence"]),
        ("Check evidence", ["Can prepare brief"]),
        ("Can prepare brief", ["Ready for preparation", "Review required"]),
    ]:
        flow["connections"][source] = {
            "main": [[{"node": name, "type": "main", "index": 0}] for name in targets]
        }
    return flow


def upgrade(flow_id):
    """Refuse unexpected graphs, shared resources and changes to the Reader."""
    from urllib.parse import quote

    if provision() != flow_id:
        raise ValueError("Wrong draft")
    path = "/api/workflows/" + quote(flow_id, safe="")
    current = request(path)
    if (
        current.get("flow_id") != flow_id
        or current.get("flow_name") != FLOW
        or current.get("is_owner") is not True
        or current.get("is_locked")
    ):
        raise ValueError("Check workflow ownership and lock")
    graph = current["flow_data"]
    reader = graph["nodes"][1]["parameters"]["agent_id"]
    target = checked_graph(reader)
    if graph == target:
        return
    if graph != reader_graph(reader):
        raise ValueError("Unrecognised draft")
    validation = request("/api/workflows/validate", {"flow_data": target})
    if validation.get("ok") is not True or validation.get("issues") != []:
        raise ValueError("SuperFlow validation failed")
    result = request(
        path,
        {
            "flow_id": flow_id,
            "flow_name": FLOW,
            "flow_data": target,
            "version": current["version"],
        },
        method="PUT",
    )
    if result.get("issues") or request(path)["flow_data"] != target:
        raise ValueError("Inspect saved graph")


def execute_checked(flow_id, prepared):
    result = request(
        "/api/workflows/execute",
        {"workflow_id": flow_id, "environment": "test", "input": [prepared["trigger"]]},
    )
    check_capacity(result)
    return result["execution_id"]


def trial(
    store, case, revision, *, timeout=180, expected=None, report=lambda stage: None
):
    """Test a single synthetic submission. Never accept partial or stale output."""
    from time import monotonic, sleep
    from urllib.parse import quote

    from .checks import prepare
    from .workflow import Workflow

    prepared = prepare(store, case, revision)
    if expected is not None and prepared["snapshot"] != expected:
        raise ValueError("Refresh changed submission")
    flow_id, inspected = provision(require_full=True)
    draft = request("/api/workflows/" + quote(flow_id, safe=""))["flow_data"]
    if draft != inspected:
        raise ValueError("Workflow changed after verifying the agent identities")
    run_id = execute_checked(flow_id, prepared)
    report("running")
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        result = request("/api/executions/" + quote(run_id, safe=""))
        if result.get("status") in ("running", "pending", "queued"):
            sleep(2)
            continue
        check_capacity(result)
        if result.get("execution_id") == run_id and result.get("status") == "failed":
            Workflow(store, case).record_failure(prepared, run_id)
            return {
                "can_prepare": False,
                "ready": False,
                "reason": "execution_failed",
                "handoff": "",
            }
        report("validate")
        return Workflow(store, case).record_run(prepared, run_id, result, report=report)
    raise TimeoutError(
        "Execution timed out. Withhold advice and check Studio before retry."
    )
