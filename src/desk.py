"""Read models for the synthetic underwriting desk. All grants stay in Workflow."""

import json

from . import checks, copilot, intake, uploads
from .discussion import assignments, threads
from .rules import STAFF, blockers
from .scenarios import replies
from .workflow import QUESTIONS, Workflow, clarification_copy, decline_grant, overlaps

PEOPLE = {p["id"]: p for p in STAFF if p["id"] != "devon"}


def roster(store):
    return store.query("""SELECT c.id,c.subject,c.revision FROM cases c JOIN inbox i ON
    i.workspace=c.workspace AND i.case_id=c.id AND i.revision=1
    WHERE c.workspace=%s ORDER BY i.received,c.subject""").fetchall()


candidates = intake.candidates


def tasks(v, hints, rev, events, sources, status=None):
    """Pending work may belong to more than one person. No inbound reply closes a topic."""
    todo, waiting = {}, {}
    assistant, broker_owner = v["assistant"], v["broker_owner"]
    questions = v["questions"]
    status = status or work_status(v, sources)
    fresh = bool(status["received"])
    if questions:
        if fresh:
            todo[assistant] = "Verify broker reply"
        else:
            waiting[assistant] = "Waiting for " + (
                "broker"
                if len(questions) > 1
                else next(iter(questions)).replace("_", " ")
            )
    if not v["review"]:
        if not questions:
            todo[assistant] = hints["prompt"] if rev == 1 else "Review updated evidence"
        if hints["elevated"]:
            todo[broker_owner] = "Review liability limits"
    for line, referral in v["referrals"].items():
        assignee = v["owners"][line]
        if not referral["accepted"]:
            todo[assignee] = "Accept referral"
        elif not v["review"]:
            waiting[assignee] = "Awaiting updated review"
    for line, r in v["requests"].items():
        owner = v["owners"][line]
        if line not in v["decisions"]:
            if PEOPLE[owner]["role"] == "cuo" and owner not in todo:
                todo[owner] = "Review chief referral"
            else:
                todo.setdefault(
                    owner,
                    "Review " + ("package" if line == "package" else line.upper()),
                )
        if line in status["replyDue"]:
            todo.setdefault(broker_owner, "Reply to broker")
        elif r["status"] == "terms_due_in_policy_system":
            waiting[broker_owner] = "Terms due in policy system"
        elif line not in v["responses"] and owner != broker_owner:
            waiting[broker_owner] = "Awaiting " + PEOPLE[owner]["name"].split()[0]
    if any(e["kind"] == "decision" for e in events):
        for reviewer, person in PEOPLE.items():
            if person["role"] == "audit":
                todo[reviewer] = "Inspect decision record"
    if status["needsSplit"]:
        todo[broker_owner] = "Check separate handling"
    assignments(events, todo, waiting, PEOPLE)
    return todo, waiting


def options(v, a, actor):
    result = {}
    for line in v["requests"]:
        owner = v["owners"][line]
        prior = v["referrals"].get(line)
        if (
            line in v["decisions"]
            or owner != actor
            or (prior and not prior["accepted"])
        ):
            continue
        role = PEOPLE[actor]["role"]
        if role not in ("underwriter", "senior"):
            continue
        opts = {}
        for action, to in [
            ("quote", None),
            ("refer", "riley"),
            ("refer", "jamie"),
            ("decline", None),
        ]:
            grounds = []
            if action == "decline":
                try:
                    grounds = decline_grant(role, line, prior, a)["grounds"]
                except ValueError:
                    continue
            errors = blockers(
                role,
                action,
                line,
                a,
                recipient_role=PEOPLE[to]["role"] if to else None,
                decline_grounds=grounds,
            )
            if action != "refer" and any(
                overlaps(QUESTIONS[k][0], line) for k in v["questions"]
            ):
                errors.insert(0, "Verify outstanding broker answers first")
            opts[to or action] = errors
        result[line] = opts
    return result


def work_status(v, sources):
    """One projection for the queue, conversation, agent context and walkthrough."""
    pending = list(v["questions"])
    decisions = v["decisions"]
    notice_due = [
        line
        for line, decision in decisions.items()
        if line not in v["responses"]
        or v["responses"][line]["details"]["outcome"] != decision["details"]["action"]
    ]
    due = [
        line
        for line, request in v["requests"].items()
        if (line == "package" or v["split"])
        and (
            line in notice_due
            or (request["request"] == "interest" and line not in v["responses"])
        )
    ]
    return {
        "pending": pending,
        "received": [key for key in pending if sources.get(key)],
        "outstanding": [key for key in v["requests"] if key not in decisions],
        "termsDue": [
            key
            for key, request in v["requests"].items()
            if request["status"] == "terms_due_in_policy_system"
        ],
        "noticeDue": notice_due,
        "replyDue": due,
        "needsSplit": bool(
            v["review"]
            and v["review"]["details"]["facts"]["scope"] == "independent"
            and not v["split"]
        ),
    }


def inspection_status(history, inspections):
    decisions = [h["sequence"] for h in history if h["kind"] == "decision"]
    finished = {i["decision"] for i in inspections}
    pending = [seq for seq in decisions if seq not in finished]
    return {
        "total": len(decisions),
        "pending": pending,
        "done": bool(decisions) and not pending,
    }


def describe(store, row, actor, full=False):
    case, rev = row["id"], row["revision"]
    w = Workflow(store, case)
    snap = store.snapshot(case, rev)
    v = w._state(snap)
    ref, name, _ = row["subject"].split(" | ")
    messages = snap["messages"]
    email = messages[0]
    contact, agency = intake.sender(email)
    uploaded = snap.get("upload")
    source_only = uploaded and uploaded["mode"] == "source_review"
    if uploaded:
        contact, agency = email["sender"].split("@", 1)
        contact = contact.replace(".", " ").title()
    hints = (
        {"logo": "FileText", "topics": [], "prompt": "Check sources", "elevated": False}
        if source_only
        else intake.hints(snap)
    )
    due = intake.deadline(email["body"])
    logo, topics = hints["logo"], hints["topics"]
    history = w._history()
    excerpts = {}
    sources = candidates(snap, v["questions"], excerpts=excerpts)
    status = work_status(v, sources)
    todo, waiting = tasks(v, hints, rev, history, sources, status)
    inspections = w.inspections(actor) if actor == "alex" else []
    audit = inspection_status(history, inspections) if actor == "alex" else None
    if audit:
        audit["finished"] = audit["total"] - len(audit["pending"])
        audit["last"] = inspections[-1]["completed"] if inspections else None
        if audit["pending"]:
            # Every referral and final disposition has its own evidence.
            # Prefer the most recent outstanding decision, as in the case view.
            latest = next(
                h for h in reversed(history) if h["sequence"] == audit["pending"][-1]
            )
            details = latest["details"]
            line = {
                "gl": "general liability",
                "property": "property",
                "package": "package",
            }[details["line"]]
            kind = {"refer": "referral", "quote": "quote", "decline": "decline"}[
                details["action"]
            ]
            todo[actor] = f"Inspect {line} {kind}"
        else:
            todo.pop(actor, None)
    complete = (
        bool(v["requests"])
        and not v["questions"]
        and all(
            k in v["decisions"]
            and item["status"] == "answered"
            and v["responses"][k]["details"]["outcome"]
            == v["decisions"][k]["details"]["action"]
            for k, item in v["requests"].items()
        )
    )
    if source_only:
        notes, who = uploads.review_status(history)
        complete = who is None
        todo = (
            {who: "Review submitted evidence" if not notes else "Review handoff"}
            if who
            else {}
        )
        waiting = {"sarah": "With underwriting"} if who == "morgan" else {}
    current = {k: t for k, t in todo.items() if k != "alex"}
    owner = next(iter(current or waiting), None)
    action = (
        todo.get(actor)
        or waiting.get(actor)
        or current.get(owner)
        or waiting.get(owner)
        or "Completed"
    )
    data = {
        "id": ref,
        "sourceReview": bool(source_only),
        "policyPending": bool(uploaded and uploaded.get("policy_pending")),
        "uploaded": bool(uploaded),
        "name": name,
        "logo": logo,
        "contact": contact.strip(),
        "agency": agency.split(" | ")[0].strip(),
        "received": email["received"],
        "last": messages[-1]["received"],
        "due": due,
        "rev": rev,
        "todo": todo,
        "waiting": waiting,
        "action": "Inspection complete" if audit and audit["done"] else action,
        "inspectionStatus": audit,
        "workflow": status,
        "owner": owner
        if source_only
        else actor
        if actor in todo or actor in waiting
        else owner,
        "complete": complete,
        "credits_exhausted": bool(
            v["recommendation"]
            and v["recommendation"]["details"].get("reason") == "credits_exhausted"
        ),
        "partial_analysis": bool(
            v["recommendation"]
            and v["recommendation"]["details"].get("supported_findings")
        ),
        "manual": bool(
            v["recommendation"]
            and not v["recommendation"]["details"].get("handoff")
            and not v["review"]
            and not complete
        ),
        "answered": bool(v["first_broker_answer"]),
    }
    if not full:
        return data
    if actor == "alex":
        data["inspections"] = inspections
    if source_only:
        return dict(
            data,
            state=v,
            conversation=copilot.archive(store, v["snapshot"], actor),
            copilot=copilot.turns(store, v["snapshot"], actor),
            messages=messages,
            deliveries=[],
            checks=uploads.source_checks(snap),
            answers={},
            answerExcerpts={},
            clarification={},
            history=history,
            team=[],
            reviews=[],
            replies={},
            hints=hints,
            replacement=None,
            topics=[],
            options={},
        )
    facts = v["review"]["details"]["facts"] if v["review"] else {}
    review = dict(facts, snapshot=v["snapshot"], split_authorized=bool(v["split"]))
    a = store.assess(case, rev, review)
    t = json.loads(checks.prepare(store, case, rev, review=review)["trigger"]["checks"])
    match = intake.replacement(snap)
    return dict(
        data,
        state=v,
        conversation=copilot.archive(store, v["snapshot"], actor),
        copilot=copilot.turns(store, v["snapshot"], actor),
        messages=messages,
        deliveries=[d for d in snap["deliveries"] if d["channel"] == "broker"],
        checks=t,
        splitInstruction=intake.split_instruction(messages),
        answers=sources,
        answerExcerpts=excerpts,
        clarification=clarification_copy(snap),
        history=history,
        team=threads(history),
        reviews=snap["reviews"],
        replies=replies(ref, snap),
        hints=hints,
        replacement=f"r{match[1][0]}-a{match[1][1]}"
        if match and not snap["reviews"]
        else None,
        topics=topics if rev == 1 else [],
        options=options(v, a, actor),
    )
