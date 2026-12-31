"""Build the independent, read-only side of a SuperFlow submission run."""

import json
import re
import secrets

from .reader import reader_input
from .rules import GUIDE, GUIDES, authority, claim_check, reconcile


def _identity(packet):
    """Conservative cross-check for the two supported exhibit layouts."""
    ref, applicant, _ = packet["subject"].split(" | ")
    ref = packet.get("reference", ref)
    if not ref or not applicant:
        return False
    for source in packet["sources"]:
        if (
            source["kind"] == "sheet"
            and source["cells"]["A1"].split("/")[0].strip() != applicant
        ):
            return False
        if source["kind"] == "page" and source["source_id"].endswith("-p1"):
            lines = [" ".join(line.split()) for line in source["text"].splitlines()]
            if f"{applicant} / {ref}" not in lines and not (
                len(lines) >= 3
                and lines[0].endswith(" " + ref)
                and lines[1] == "New business request"
                and lines[2] == applicant
            ):
                return False
    return True


def _loss_amounts(packet):
    """Only reconcile explicit paid, outstanding and incurred triples."""
    pattern = re.compile(
        r"^Claim (\S+) [^\n]+ / (Open|Closed)\n"
        r"Paid / outstanding \$([\d,]+) / \$([\d,]+)\nIncurred \$([\d,]+)$",
        re.MULTILINE,
    )
    # The alternate experience report states coverage on the claim line.
    alternate = re.compile(
        r"^(Property|General liability) +/ +([A-Z]+-\d+), [^\n]+\. (Open|Closed)\.\n"
        r"Gross paid \$([\d,]+)\. Outstanding \$([\d,]+)\. Incurred \$([\d,]+)\.$",
        re.MULTILINE,
    )
    for src in packet["sources"]:
        if src["kind"] != "page":
            continue
        text = src["text"]
        entries = []
        for match in pattern.finditer(text):
            headings = re.findall(
                r"^\d+\s+(PROPERTY|GENERAL LIABILITY)$",
                text[: match.start()],
                re.MULTILINE,
            )
            entries.append((headings[-1] if headings else "", *match.groups()))
        if "Experience report" in text:
            entries.extend(alternate.findall(text))
        if "Experience report" in text or "Loss history by coverage" in text:
            markers = re.findall(
                r"^(?:Claim\s+\S+|(?:Property|General liability) +/ +[A-Z]+-\d+\b)",
                text,
                re.MULTILINE | re.IGNORECASE,
            )
            if len(markers) != len(entries) or len({e[1] for e in entries}) != len(
                entries
            ):
                raise ValueError("Reconcile all claim identifiers and statuses")
            if not entries and not re.search(
                r"Claims None reported|No reported claims|See continuation",
                text,
                re.IGNORECASE,
            ):
                raise ValueError("Verify report before inferring loss history")
        for coverage, claim, status, *figures in entries:
            if not coverage or any(
                not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)", s) for s in figures
            ):
                raise ValueError("Check claim coverage and dollar amounts")
            values = [int(s.replace(",", "")) for s in figures]
            yield {
                "scope": {"PROPERTY": "property", "GENERAL LIABILITY": "gl"}.get(
                    coverage.upper(), "both"
                ),
                "source": src["source_id"],
                "claim": claim,
                "status": status,
                "paid": values[0],
                "outstanding": values[1],
                "incurred": values[2],
                "check": claim_check(*values),
            }


def _schedule(rows, cities):
    totals = reconcile(rows, sorted({row["address"] for row in rows}))
    actual = {row["address"].split(", ")[-1][:-3] for row in rows}
    return {
        "rows": rows,
        "sites": totals["sites"],
        "buildings": totals["buildings"],
        "subtotal_usd": str(totals["known_usd"]),
        "missing_values": totals["missing_values"],
        "city_differences": sorted(set(cities) ^ actual) if cities else [],
        # An unverified figure can warn of a possible escalation, never clear it.
        "if_subtotal_confirmed": authority(totals["known_usd"], False),
    }


def prepare(store, case, revision, *, review=None, as_of=None, run_ref=None):
    """Only application code can supply a human review. Never accept it from Lyzr."""
    with store.db.transaction():
        snap = store.snapshot(case, revision)
        if snap.get("upload", {}).get("mode") == "source_review":
            from .uploads import source_checks

            if snap["guide"] not in GUIDES:
                raise ValueError("Refresh the guide")

            return {
                "snapshot": [
                    store.ws,
                    str(case),
                    snap["guide"],
                    revision,
                    snap["sequence"],
                ],
                "trigger": {
                    "run_ref": run_ref or secrets.token_urlsafe(24),
                    "reader_input": json.dumps(
                        reader_input(snap), separators=(",", ":")
                    ),
                    "checks": json.dumps(source_checks(snap), separators=(",", ":")),
                },
            }
        assessment = store.assess(case, revision, review, as_of=as_of)
        if not assessment["current"]:
            raise ValueError("Refresh the guide")
        packet = reader_input(snap)
        if not _identity(packet):
            raise ValueError("Verify applicant across exhibits")
        exhibits = assessment["exhibits"]
        if exhibits["unsupported"]:
            raise ValueError("Unmapped exhibits require review")
        schedules = {
            key: _schedule(rows, exhibits["cities"])
            for key, rows in exhibits["schedules"].items()
        }
        issues = [
            dict(item, id=f"issue-{i}")
            for i, item in enumerate(assessment["issues"], 1)
        ]
        claims = list(_loss_amounts(packet))
        for claim in claims:
            if claim["check"] != "reconciled" or claim["status"] == "Open":
                issues.append(
                    {
                        "id": f"issue-{len(issues) + 1}",
                        "rule": "F1",
                        "scope": claim["scope"],
                        "source": claim["source"],
                        "kind": "verify",
                        "reason": f"Review {claim['claim']} ({claim['status']}, {claim['check']})",
                    }
                )
        checks = {
            "guide": snap["guide"],
            "rules": GUIDE["rules"],
            "review_day": assessment["review_day"],
            "application": exhibits["form"] + "-p1",
            "limits_usd": exhibits["limits"],
            "requested_cities": exhibits["cities"],
            "schedules": schedules,
            "reports": exhibits["reports"],
            "claims": claims,
            "active_schedule_candidate": assessment["schedule"],
            "active_report_candidate": assessment["report"],
            "issues": issues,
            "authority": {
                "verified_amount_band": assessment["authority"],
                "complete_inventory": assessment["complete_inventory"],
                "limits_usd": GUIDE["property_limit"],
                "assigned_role": store.query(
                    "SELECT role FROM staff WHERE workspace=%s AND id=%s", snap["owner"]
                ).fetchone()["role"],
                "referral_grounds": [
                    i["id"] for i in issues if i["kind"] == "mandatory_referral"
                ],
                "decision": "human_only",
            },
            "scope": assessment["scope"],
            "split_authorized": assessment["split_authorized"],
        }
        if snap["deliveries"]:
            from .workflow import Workflow

            history = Workflow(store, case)._history()
            states = {}
            for event in history:
                detail = event["details"]
                if event["kind"] == "questions_sent":
                    for topic in detail["topics"]:
                        states[topic] = {
                            "status": "awaiting_response"
                            if event["revision"] == revision
                            else "check_reply",
                            "asked_revision": event["revision"],
                        }
                elif event["kind"] == "answer_verified":
                    states[detail["topic"]].update(
                        status="verified_by_reviewer",
                        source=detail["source"],
                        verified_revision=event["revision"],
                    )
            from .intake import candidates

            pending = {
                topic: {"asked": entry["asked_revision"]}
                for topic, entry in states.items()
                if entry["status"] != "verified_by_reviewer"
            }
            for topic, sources in candidates(snap, pending).items():
                states[topic].update(
                    status="review_candidate" if sources else "awaiting_response",
                    candidate_sources=list(sources),
                )
            checks["clarification_state"] = states
        # No workspace identifiers, credentials, permission grants or review tokens to the model.
        return {
            "snapshot": assessment["snapshot"],
            "trigger": {
                "run_ref": run_ref or secrets.token_urlsafe(24),
                "reader_input": json.dumps(packet, separators=(",", ":")),
                "checks": json.dumps(checks, separators=(",", ":")),
            },
        }


def run_check(filename, function, schema, trigger, output):
    """Run the local, version-controlled JS on data only. Never execute returned code."""
    import os
    import subprocess

    from .studio import validator

    script = (
        validator(filename)
        + f"""
const args = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify({function}(...args)));
"""
    )
    result = subprocess.run(
        ["node", "-e", script],
        input=json.dumps([trigger, output, schema]),
        text=True,
        capture_output=True,
        env={"PATH": os.environ["PATH"]},
        timeout=10,
        check=True,
    )
    return json.loads(result.stdout)


def replay(trigger, output):
    from .studio import SCHEMA

    return run_check("check.js", "checkEvidence", SCHEMA, trigger, output)


def verify(
    store, prepared, run_id, execution, *, review=None, as_of=None, advice=False
):
    """Reject unexpected, incomplete, stale or modified outputs before the handoff."""
    from .studio import validate

    trigger = prepared["trigger"]
    if not run_id or execution.get("execution_id") != run_id:
        raise ValueError("Execution mismatch")
    if execution.get("status") not in ("success", "completed"):
        raise ValueError("Incomplete execution")
    nodes = execution["node_outputs"]

    def single(name):
        ports = nodes.get(name)
        if not isinstance(ports, dict) or set(ports) != {"0"} or len(ports["0"]) != 1:
            raise ValueError("Expected a single result from " + name)
        return ports["0"][0]

    reader = single("Read evidence")
    if (
        single("Submission") != trigger
        or reader.get("status") != "completed"
        or any(reader.get(key) != value for key, value in trigger.items())
    ):
        raise ValueError("Unexpected input")
    expected = replay(trigger, reader["output"])
    ready = "Ready for preparation"
    review_node = "Review required"
    result = single("Check evidence")
    if advice:
        if ready in nodes or (review_node in nodes) == expected["can_prepare"]:
            raise ValueError("Unexpected evidence routing")
        if not expected["can_prepare"] and single(review_node) != result:
            raise ValueError("Modified rejection")
    else:
        target, unused = (
            (ready, review_node) if expected["can_prepare"] else (review_node, ready)
        )
        if unused in nodes or single(target) != result:
            raise ValueError("Unexpected branch")
    yes, no = ([result], []) if expected["can_prepare"] else ([], [result])
    if nodes.get("Can prepare brief") != {"0": yes, "1": no}:
        raise ValueError("Incorrect routing")
    for key in ("reason", "run_ref", "can_prepare"):
        if result[key] != expected[key] or type(result[key]) is not type(expected[key]):
            raise ValueError("Inconsistent evidence check")
    if expected["can_prepare"]:
        brief = json.loads(expected["brief_input"])
        validate(brief["unverified_reader"], brief["evidence"])
        # Studio can reorder object keys in a recorded run. Compare the
        # entire model projection with strict JSON types and row ordering.
        if json.dumps(
            json.loads(result.get("preparer_input", "null")), sort_keys=True
        ) != json.dumps(json.loads(expected["preparer_input"]), sort_keys=True):
            raise ValueError("Modified Preparer context")
        if json.dumps(json.loads(result["brief_input"]), sort_keys=True) != json.dumps(
            brief, sort_keys=True
        ):
            raise ValueError("Modified handoff")
    elif result["brief_input"] != "":
        raise ValueError("Unexpected handoff")
    if advice:
        from .preparer import verify_advice

        expected = verify_advice(nodes, result)
    workspace, case, _, revision, _ = prepared["snapshot"]
    if (
        workspace != store.ws
        or prepare(
            store,
            case,
            revision,
            review=review,
            as_of=as_of,
            run_ref=trigger["run_ref"],
        )
        != prepared
    ):
        raise ValueError("Refresh changed submission")
    return expected
