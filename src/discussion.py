"""Internal correspondence belongs to the file and never enters broker deliveries."""

from .workflow import require

TOPICS = {
    "file": "Submission",
    "schedule": "Locations and values",
    "installer": "Installation",
    "history": "Claims history",
    "limits": "Coverage and limits",
    "authority": "Quote authority",
    "request": "Broker request",
}


def threads(events):
    queries = {}
    for event in events:
        d = event["details"]
        if event["kind"] == "team_question":
            queries[event["sequence"]] = {"ask": event, "reply": None, "closed": None}
        if event["kind"] in ("team_reply", "team_closed"):
            field = "reply" if event["kind"] == "team_reply" else "closed"
            queries[d["question"]][field] = event
    return list(reversed(queries.values()))


def assignments(events, todo, waiting, people):
    for thread in reversed(threads(events)):
        if thread["closed"]:
            continue
        sender = thread["ask"]["actor"]
        recipient = thread["ask"]["details"]["recipient"]
        if thread["reply"]:
            todo[sender] = "Read reply from " + people[recipient]["name"].split()[0]
        else:
            todo[recipient] = (
                "Answer " + people[sender]["name"].split()[0] + "’s question"
            )
            waiting.setdefault(
                sender, "Waiting for " + people[recipient]["name"].split()[0]
            )


def discuss(workflow, snap, actor, body, people):
    """Invoked inside the same workspace lock and snapshot check as other commands."""
    require(
        actor in people and actor != "alex",
        "This profile can only read the discussion.",
    )
    op = body["command"]
    revision = snap["revision"]
    message = body.get("message", "")
    if op != "team_closed":
        require(
            isinstance(message, str) and 0 < len(message.strip()) <= 1500,
            "Write a message of up to 1,500 characters.",
        )
        message = message.strip()
    if op == "team_question":
        recipient = body["recipient"]
        require(
            recipient in people and recipient not in (actor, "alex"),
            "Select another reviewer.",
        )
        topic = body.get("topic", "file")
        require(topic in TOPICS, "Select a topic.")
        source = body.get("source")
        if source:
            allowed = {f"r{m['revision']}-email" for m in snap["messages"]}
            allowed.update(
                f"r{m['revision']}-a{d['ordinal']}"
                for m in snap["messages"]
                for d in m["files"]
            )
            require(source in allowed, "Choose a source on this submission.")
        workflow._log(
            revision,
            op,
            actor,
            recipient=recipient,
            topic=topic,
            reason=message,
            source=source or None,
        )
        return
    item = next(
        (
            q
            for q in threads(workflow._history())
            if q["ask"]["sequence"] == body["question"]
        ),
        None,
    )
    require(
        item and not item["closed"], "This question is unavailable or already resolved."
    )
    ask = item["ask"]
    if op == "team_reply":
        require(
            not item["reply"] and actor == ask["details"]["recipient"],
            "Only the requested reviewer can answer once.",
        )
        workflow._log(
            revision,
            op,
            actor,
            question=ask["sequence"],
            reason=message,
            recipient=ask["actor"],
        )
    else:
        require(
            actor == ask["actor"] and item["reply"],
            "Only the requester can mark a reply reviewed.",
        )
        workflow._log(
            revision, op, actor, question=ask["sequence"], reason="Reply reviewed"
        )
