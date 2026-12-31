"""Human actions on one local submission. Only the application invokes these commands."""

import json
import re
from contextlib import contextmanager

from psycopg.types.json import Jsonb

from . import intake
from .checks import _identity, _loss_amounts
from .reader import reader_input
from .rules import GUIDE, STAFF, blockers

# The broker receives only reviewed, server-rendered prompts. One message may
# ask several questions. Each answer still requires a separate human check.
QUESTIONS = {
    "schedule": (
        "both",
        "Please confirm the final schedule and provide values for every requested location.",
    ),
    "installer": (
        "gl",
        "Who signs the installation contract, the applicant or the customer?",
    ),
    "history": (
        "both",
        "Please send five years of readable claims history for both lines, issued within the last 90 days.",
    ),
    "claim_update": (
        "both",
        "Please send the carrier’s latest status and outstanding amounts for the open claims.",
    ),
    "building": (
        "property",
        "Please confirm construction, use and sprinkler protection for each building.",
    ),
    "limits": (
        "gl",
        "Please confirm the liability limits requested for each coverage.",
    ),
}


def clarification_copy(snap):
    """The preview and delivery use the same approved text for this snapshot."""
    contact, _ = intake.sender(snap["messages"][0])
    name = contact.split()[0] if contact and "@" not in contact else None
    author = next(
        (p["name"] for p in STAFF if p["id"] == snap["assistant"]), "Tarnfield"
    )
    questions = {key: item[1] for key, item in QUESTIONS.items()}
    if snap["revision"] == 1:
        h = intake.hints(snap)
        if h["damaged"] and not h["history"]:
            questions["history"] = (
                f"The attachment {h['damaged']} arrived damaged. Could you send a replacement covering five years of property and general liability claims, issued within the last 90 days?"
            )
        elif not h["history"]:
            questions["history"] = (
                "When available, could you forward the carrier’s report covering five years of property and general liability claims, issued within the last 90 days?"
            )
        elif h["history"] == "stale_issue":
            questions["history"] = (
                "The claims report is outside our 90-day window. Could you send a new report covering five years of property and general liability claims?"
            )
        if h["missing"]:
            questions["schedule"] = (
                f"The application lists {h['expected']} sites. We matched {h['sites']} on the schedule. Could you confirm whether {', '.join(h['missing'])} is included and send the complete schedule with values for each site?"
            )
        if h["conflict"]:
            questions["installer"] = (
                "The installation details in your note and the application differ. Who signs the installation contract, the applicant or the customer?"
            )
    return {
        "greeting": f"Hi {name}," if name else "Hello,",
        "questions": questions,
        "closing": f"Thank you,\n{author}\nTarnfield Commercial Insurance",
    }


def clarification_text(snap, topics):
    copy = clarification_copy(snap)
    return "\n\n".join(
        [
            copy["greeting"],
            *(copy["questions"][key] for key in sorted(topics)),
            copy["closing"],
        ]
    )


LINES = ("package", "property", "gl")
FLAGS = {
    "identity_verified",
    "values_verified",
    "gl_loss_review",
    "property_loss_review",
}
FIELDS = FLAGS | {
    "scope",
    "schedule",
    "report",
    "industry",
    "installer",
    "inventory",
    "uses",
    "requests",
}
LINE_NAMES = {
    "package": "the combined package",
    "property": "property",
    "gl": "general liability",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def reason(text):
    require(
        isinstance(text, str) and 1 <= len(text.strip()) <= 2000, "Provide a reason"
    )
    return text.strip()


def rationale(text):
    text = reason(text)
    words = re.findall(r"[a-z0-9]+", text.casefold())
    filler = {
        "test",
        "testing",
        "ok",
        "okay",
        "yes",
        "no",
        "asdf",
        "asd",
        "asdasd",
        "foo",
        "bar",
        "placeholder",
        "tbd",
        "none",
        "n",
        "a",
        "todo",
        "dummy",
        "blah",
        "reason",
        "lorem",
        "ipsum",
    }
    require(
        not re.search(
            r"\b(?:asd(?:asd)*[a-z]*|qwerty\w*|asdf\w*|todo|placeholder|lorem ipsum)\b",
            text,
            re.IGNORECASE,
        )
        and len(set(words)) >= 2
        and any(w not in filler and len(set(w)) >= 3 for w in words)
        and not re.fullmatch(
            r"(?:looks good|all good|no reason|no comment|not applicable|as above|just testing)",
            " ".join(words),
        ),
        "Explain which fact or rule supports this action.",
    )
    return text


def overlaps(a, b):
    return a == b or a in ("package", "both") or b in ("package", "both")


def project(snap, events):
    """Rebuild work from immutable history. Inbound mail reopens evidence review,
    never erases a referral or treats a delivery as an answer by itself."""
    owners = {line: snap["owner"] for line in LINES}
    questions, decisions, referrals, answered = {}, {}, {}, {}
    review = recommendation = first_response = None
    split = None
    for event in events:
        d, kind = event["details"], event["kind"]
        if kind == "questions_sent":
            for topic in d["topics"]:
                questions[topic] = {
                    "asked": event["revision"],
                    "by": event["actor"],
                    "operation": d["operation"],
                    "sent": event["created"],
                }
        elif kind == "answer_verified":
            questions.pop(d["topic"], None)
        elif kind == "decision" and d["action"] == "refer":
            owners[d["line"]] = d["recipient"]
            referrals[d["line"]] = dict(event, accepted=False)
        elif kind == "handoff_accepted":
            referrals[d["line"]]["accepted"] = True
        if kind == "broker_answer" and first_response is None:
            first_response = event
        if event["revision"] != snap["revision"]:
            continue
        if kind == "document_review":
            review = recommendation = None
        elif kind == "review":
            review = event
        elif kind == "split_approved":
            split = event
        elif kind == "agent_report":
            recommendation = event
        elif kind == "decision" and d["action"] != "refer":
            decisions[d["line"]] = event
        elif kind == "broker_answer":
            answered[d["line"]] = event
    return {
        "owners": owners,
        "broker_owner": snap["owner"],
        "assistant": snap["assistant"],
        "questions": questions,
        "decisions": decisions,
        "referrals": referrals,
        "responses": answered,
        "first_broker_answer": first_response,
        "requests": request_status(review, answered),
        "review": review,
        "recommendation": recommendation,
        "split": split,
    }


def request_status(review, answered):
    """A quote decision notice cannot fulfil a request for priced terms."""
    if not review:
        return {}
    result = {}
    for line, request in review["details"]["facts"]["requests"].items():
        reply = answered.get(line)
        outcome = reply["details"]["outcome"] if reply else None
        if not reply:
            status = "awaiting_response"
        elif outcome == "quote" and request == "terms":
            status = "terms_due_in_policy_system"
        else:
            status = "answered"
        result[line] = {"request": request, "status": status}
    return result


class Workflow:
    def __init__(self, store, case):
        self.s, self.case = store, case

    def _history(self):
        return self.s.query(
            """SELECT sequence,revision,actor,created::text,kind,details FROM events
                WHERE workspace=%s AND case_id=%s ORDER BY sequence""",
            self.case,
        ).fetchall()

    def _state(self, snap):
        state = project(snap, self._history())
        token = [
            self.s.ws,
            str(self.case),
            snap["guide"],
            snap["revision"],
            snap["sequence"],
        ]
        state["snapshot"] = token
        state["received"] = snap["messages"][0]["received"]
        state["subject"] = snap["subject"]
        return state

    def view(self, revision):
        with self.s.db.transaction():
            return self._state(self.s.snapshot(self.case, revision))

    @contextmanager
    def _command(self, token, actor):
        with self.s.db.transaction():
            require(isinstance(token, list) and len(token) == 5, "Refresh case")
            snap = self.s.snapshot(self.case, token[3])
            state = self._state(snap)
            require(token == state["snapshot"], "Refresh changed submission")
            roles = {
                r["id"]: r["role"]
                for r in self.s.query(
                    "SELECT id,role FROM staff WHERE workspace=%s FOR SHARE"
                ).fetchall()
            }
            require(actor in roles, "Unknown staff member")
            yield snap, state, roles

    def _log(self, rev, kind, actor, **details):
        self.s._event(self.case, rev, kind, actor, details)

    @staticmethod
    def _sources(snap, sources):
        index = {item["source_id"]: item for item in reader_input(snap)["sources"]}
        require(
            isinstance(sources, list)
            and sources
            and all(
                isinstance(k, str)
                and k in index
                and index[k]["kind"] in ("page", "email", "sheet", "row")
                for k in sources
            ),
            "Cite readable original evidence",
        )
        return index

    @staticmethod
    def _reviewer(state, actor, roles):
        if actor == state["assistant"] and roles[actor] == "assistant":
            return
        require(
            actor in state["owners"].values()
            and roles[actor] in ("underwriter", "senior"),
            "Assigned reviewer required",
        )

    def approve_split(self, token, actor, email, excerpt, why):
        with self._command(token, actor) as (snap, state, roles):
            require(
                actor == state["broker_owner"]
                and roles[actor] == "underwriter"
                and not state["decisions"]
                and "package" not in state["referrals"]
                and not state["split"]
                and not state["responses"],
                "Only the assigned underwriter can authorise separate handling before disposition",
            )
            require(isinstance(excerpt, str), "Cite the broker instruction")
            instruction = intake.split_instruction(snap["messages"])
            require(
                instruction
                and instruction == {"email": email, "excerpt": excerpt.strip()},
                "Use the current broker instruction authorizing separate handling. Clarify any conflicts first.",
            )
            source = self._sources(snap, [email])[email]
            require(
                source["kind"] == "email" and reason(excerpt) in source["text"],
                "Cite the broker’s request for separate handling",
            )
            self._log(
                token[3],
                "split_approved",
                actor,
                email=email,
                excerpt=excerpt,
                reason=rationale(why),
            )

    def review(self, token, actor, facts, sources, why):
        """Full, sourced set of current attestations. Omitted fields remain unknown."""
        with self._command(token, actor) as (snap, state, roles):
            self._reviewer(state, actor, roles)
            require(
                isinstance(facts, dict) and not set(facts) - FIELDS,
                "Unsupported human field",
            )
            require(
                all(type(facts[k]) is bool for k in FLAGS & facts.keys()),
                "Use explicit confirmation",
            )
            mode = facts.get("scope")
            require(mode in ("independent", "package"), "Confirm scope")
            if mode == "independent":
                require(
                    intake.split_instruction(snap["messages"]),
                    "Separate handling needs a clear current instruction from the broker. Review the coverage scope.",
                )
            lines = {"package"} if mode == "package" else {"gl", "property"}
            require(
                isinstance(facts.get("requests"), dict)
                and set(facts["requests"]) == lines
                and all(
                    v in ("interest", "terms", "review")
                    for v in facts["requests"].values()
                ),
                "Record the original request for each scope",
            )
            for line in (
                set(state["referrals"])
                | set(state["decisions"])
                | set(state["responses"])
            ):
                require(line in lines, "Preserve prior scope")
            require(
                not all(line in state["decisions"] for line in lines),
                "Decision already recorded",
            )
            if state["review"]:
                old = state["review"]["details"]["facts"]
                for line in set(state["decisions"]) | set(state["responses"]):
                    require(
                        old["requests"][line] == facts["requests"][line],
                        "Preserve answered request",
                    )
            self._sources(snap, sources)
            require(
                isinstance(facts.get("inventory", []), list)
                and all(
                    isinstance(k, (list, tuple))
                    and len(k) == 2
                    and all(isinstance(v, str) for v in k)
                    for k in facts.get("inventory", [])
                ),
                "Check building inventory",
            )
            require(
                all(
                    isinstance(facts.get(key, ""), str)
                    for key in ("schedule", "report", "industry", "installer")
                ),
                "Check text fields",
            )
            require("r1-email" in sources, "Cite the original request")
            if token[3] > 1:
                require(
                    f"r{token[3]}-email" in sources, "Review the latest correspondence"
                )
            require(
                isinstance(facts.get("uses", {}), dict)
                and all(isinstance(v, str) for v in facts.get("uses", {}).values()),
                "Check building uses",
            )
            assessment = self.s.assess(self.case, token[3], dict(facts, snapshot=token))
            exhibits = assessment["exhibits"]
            require(exhibits["form"] + "-p1" in sources, "Cite the application")
            for name, collection in (("report", "reports"), ("schedule", "schedules")):
                require(
                    name not in facts or facts[name] in exhibits[collection],
                    "Check selected " + name,
                )
            rows = exhibits["schedules"].get(assessment["schedule"], [])
            require(
                isinstance(facts.get("uses", {}), dict)
                and set(facts.get("uses", {})) <= {r["source"] for r in rows},
                "Check building references",
            )
            if facts.get("values_verified"):
                known_uses = set(GUIDE["uses"]) | {
                    "upholstery_manufacturing",
                    "workshop",
                    "other_confirmed",
                }
                require(
                    rows
                    and all(
                        facts.get("uses", {}).get(r["source"]) in known_uses
                        for r in rows
                    ),
                    "Confirm each building use or leave property values open",
                )
                require(
                    assessment["schedule"]
                    and any(
                        src == assessment["schedule"]
                        or src.startswith(assessment["schedule"] + "-")
                        for src in sources
                    ),
                    "Cite selected schedule",
                )
            if facts.get("gl_loss_review") or facts.get("property_loss_review"):
                require(
                    assessment["report"]
                    and any(
                        src.startswith(assessment["report"] + "-") for src in sources
                    ),
                    "Cite selected loss report",
                )
            self._log(
                token[3],
                "review",
                actor,
                facts=facts,
                sources=sources,
                reason=rationale(why),
                authority=assessment["authority"],
                issues=assessment["issues"],
            )

    def resolve(self, token, actor, topic, source, why):
        with self._command(token, actor) as (snap, state, roles):
            self._reviewer(state, actor, roles)
            pending = state["questions"].get(topic)
            self._sources(snap, [source])
            require(
                pending
                and any(
                    source.startswith(f"r{i}-")
                    for i in range(pending["asked"] + 1, token[3] + 1)
                ),
                "A pending question needs later evidence",
            )
            require(
                source in intake.candidates(snap, {topic: pending})[topic],
                "Use later evidence about this question",
            )
            self._log(
                token[3],
                "answer_verified",
                actor,
                topic=topic,
                source=source,
                operation=pending["operation"],
                reason=reason(why),
            )

    def ask(self, token, actor, topics, operation):
        require(
            isinstance(topics, list)
            and topics
            and all(isinstance(t, str) and t in QUESTIONS for t in topics)
            and len(set(topics)) == len(topics),
            "Choose distinct supported questions",
        )
        return self._broker(token, actor, operation, topics=sorted(topics))

    def respond(self, token, actor, line, operation):
        """Record a reviewed response in the broker stand-in. Never issues a policy."""
        return self._broker(token, actor, operation, line=line)

    def _broker(self, token, actor, operation, *, topics=None, line=None):
        require(
            isinstance(operation, str) and 0 < len(operation.strip()) <= 100,
            "Delivery ID required",
        )
        with self.s.db.transaction():
            self.s.query("SELECT id FROM workspaces WHERE id=%s FOR UPDATE").fetchone()
            prior = self.s.query(
                """SELECT case_id,revision,actor,channel,payload FROM deliveries
                                WHERE workspace=%s AND operation_id=%s""",
                operation,
            ).fetchone()
            if prior:
                p = prior["payload"]
                require(
                    str(prior["case_id"]) == str(self.case)
                    and prior["channel"] == "broker"
                    and prior["revision"] == token[3]
                    and prior["actor"] == actor
                    and p.get("topics") == topics
                    and p.get("line") == line,
                    "Delivery ID already used",
                )
                return False
            with self._command(token, actor) as (snap, state, roles):
                payload = {"to": snap["messages"][0]["sender"]}
                if topics:
                    require(
                        actor == state["assistant"] and roles[actor] == "assistant",
                        "Assigned assistant required",
                    )
                    require(
                        not set(topics).intersection(state["questions"]),
                        "Question already outstanding",
                    )
                    require(
                        not any(
                            overlaps(QUESTIONS[t][0], l)
                            for t in topics
                            for l in state["decisions"]
                        ),
                        "Decision already recorded for this scope",
                    )
                    payload.update(
                        kind="clarify",
                        topics=topics,
                        text=clarification_text(snap, topics),
                    )
                    self._log(
                        token[3],
                        "questions_sent",
                        actor,
                        operation=operation,
                        topics=topics,
                    )
                else:
                    require(
                        actor == state["broker_owner"]
                        and roles[actor] == "underwriter",
                        "Response owner required",
                    )
                    review = state["review"]
                    require(
                        review
                        and line in review["details"]["facts"]["requests"]
                        and (line == "package" or state["split"]),
                        "Confirm response scope",
                    )
                    facts = review["details"]["facts"]
                    require(
                        facts.get("identity_verified")
                        and _identity(reader_input(snap)),
                        "Verify identity",
                    )
                    decision = state["decisions"].get(line)
                    if decision:
                        outcome = decision["details"]["action"]
                        text = {
                            "quote": "We have decided to offer terms for",
                            "decline": "We have declined",
                        }[outcome]
                    else:
                        require(
                            facts["requests"][line] == "interest",
                            "A decision is required for this request",
                        )
                        outcome = "interest"
                        text = "We are interested in reviewing"
                    prior_answer = state["responses"].get(line)
                    require(
                        not prior_answer
                        or prior_answer["details"]["outcome"] == "interest"
                        and decision,
                        "Response already recorded",
                    )
                    payload.update(
                        kind=outcome,
                        line=line,
                        text=f"{text} {LINE_NAMES[line]}."
                        + (
                            " This is subject to underwriting review."
                            if outcome == "interest"
                            else ""
                        ),
                    )
                    self._log(
                        token[3],
                        "broker_answer",
                        actor,
                        operation=operation,
                        line=line,
                        outcome=outcome,
                        decision=decision["sequence"] if decision else None,
                    )
                self.s.query(
                    """INSERT INTO deliveries(workspace,case_id,revision,channel,operation_id,actor,payload)
                    VALUES (%s,%s,%s,'broker',%s,%s,%s)""",
                    self.case,
                    token[3],
                    operation,
                    actor,
                    Jsonb(payload),
                )
                return True

    def accept(self, token, actor, line, why):
        with self._command(token, actor) as (_, state, roles):
            ref = state["referrals"].get(line)
            require(
                ref
                and ref["details"]["recipient"] == actor
                and roles[actor] in ("senior", "cuo")
                and not ref["accepted"],
                "Outstanding named referral required",
            )
            self._log(
                token[3],
                "handoff_accepted",
                actor,
                line=line,
                referral=ref["sequence"],
                reason=reason(why),
            )

    def record_failure(self, prepared, execution_id, *, failure="execution_failed"):
        """A failed execution cannot leave older advice presented as current."""
        with self.s.db.transaction():
            token = prepared["snapshot"]
            require(
                self.view(token[3])["snapshot"] == token, "Refresh changed submission"
            )
            self._log(
                token[3],
                "agent_report",
                "superflow",
                execution_id=execution_id,
                guide=token[2],
                based_on=token[-1],
                reason=failure,
                handoff=None,
            )

    def record_run(
        self, prepared, execution_id, execution, *, report=lambda stage: None
    ):
        """Internal worker only. Recheck the actual SuperFlow branches under the case lock."""
        from . import checks, correction, preparer, reviewer, studio

        token = prepared["snapshot"]
        require(token[1] == str(self.case), "Wrong case")
        # Reject a stale or forged run before sending anything for secondary review.
        original = checks.verify(self.s, prepared, execution_id, execution, advice=True)
        if original["ready"]:
            report("reviewing")
        verdict = reviewer.advice(prepared, original) if original["ready"] else None
        assessed, verdict = correction.review_once(
            prepared, execution["node_outputs"], original, verdict, report=report
        )
        report("recording")
        with self.s.db.transaction():
            self.s._lock(self.case, token[3])
            result = checks.verify(
                self.s, prepared, execution_id, execution, advice=True
            )
            if result != original:
                raise ValueError("Advice changed during independent review")
            result = assessed
            supported = []
            manual_checks = []
            if verdict is not None and verdict.get("accepted") is not True:
                supported = reviewer.supported_findings(
                    execution["node_outputs"], result, verdict
                )
                if supported:
                    # Preserve only the original rule checks for omitted findings.
                    # Never surface their unsupported prose as evidence.
                    draft = json.loads(original["handoff"])
                    omitted = {
                        issue
                        for finding, review in zip(
                            draft["findings"], verdict["reviews"]
                        )
                        if review["verdict"] == "unsupported"
                        for issue in finding["issue_ids"]
                    }
                    manual_checks = list(
                        dict.fromkeys(
                            item["reason"]
                            for item in draft["checks"]["issues"]
                            if item["id"] in omitted
                        )
                    )
                result = dict(
                    result,
                    ready=False,
                    reason=verdict.get("reason", "unsupported_meaning"),
                    handoff="",
                )
            self._log(
                token[3],
                "agent_report",
                "superflow",
                execution_id=execution_id,
                independent_review=verdict,
                supported_findings=supported,
                manual_checks=manual_checks,
                models=[studio.config()["model"], preparer.config()["model"]],
                contract_release=studio.release_id(
                    studio.config(),
                    preparer.config(),
                    preparer.graph("reader", "preparer"),
                ),
                guide=token[2],
                based_on=token[-1],
                run_ref=prepared["trigger"]["run_ref"],
                reader_output=json.loads(
                    execution["node_outputs"]["Check evidence"]["0"][0]["brief_input"]
                )["unverified_reader"]
                if result["ready"]
                else None,
                reason=result["reason"],
                handoff=json.loads(result["handoff"]) if result["ready"] else None,
            )
            return result

    def decide(
        self, token, actor, line, action, why, *, recipient=None, manual_reason=None
    ):
        """Serialise eligibility, decision, evidence reference and simulated policy write."""
        with self._command(token, actor) as (snap, state, roles):
            require(
                line in LINES and action in ("refer", "quote", "decline"),
                "Unknown decision",
            )
            require(
                state["owners"][line] == actor
                and roles[actor] in ("underwriter", "senior"),
                "Assigned decision maker required",
            )
            require(line not in state["decisions"], "Decision already recorded")
            require(
                (action == "refer") == (recipient is not None),
                "Only referrals require a recipient",
            )
            prior = state["referrals"].get(line)
            require(
                not prior or prior["accepted"], "Accept the handoff before deciding"
            )
            reviewed = state["review"]
            require(
                reviewed and line in reviewed["details"]["facts"]["requests"],
                "Review current facts and scope",
            )
            facts = reviewed["details"]["facts"]
            packet = reader_input(snap)
            require(_identity(packet), "Cross-check applicant identity")
            assessment = self.s.assess(
                self.case,
                token[3],
                dict(facts, snapshot=token, split_authorized=bool(state["split"])),
            )
            require(
                assessment["guide"] == snap["guide"] and assessment["current"],
                "Refresh guide",
            )
            require(
                not assessment["exhibits"]["unsupported"], "Review unsupported evidence"
            )
            claims = list(_loss_amounts(packet))
            if action != "refer":
                require(
                    not any(
                        overlaps(QUESTIONS[q][0], line) for q in state["questions"]
                    ),
                    "Resolve outstanding broker questions for this scope",
                )
                require(
                    not any(
                        c["check"] != "reconciled"
                        and overlaps(c["scope"], line)
                        and c["source"].startswith((assessment["report"] or "") + "-")
                        for c in claims
                    ),
                    "Reconcile loss amounts before decision",
                )
            grant = None
            if action == "decline":
                # Separate fictional delegation. Never clears exceptions for a quote.
                grant = decline_grant(roles[actor], line, prior, assessment)
            errors = blockers(
                roles[actor],
                action,
                line,
                assessment,
                recipient_role=roles.get(recipient),
                decline_grounds=grant["grounds"] if grant else (),
            )
            require(not errors, " | ".join(errors))
            report = state["recommendation"]
            available = report and report["details"]["handoff"]
            if not available:
                require(manual_reason, "Explain why the decision uses manual review")
                rationale(manual_reason)
            evidence = {
                "revision": token[3],
                "sequence": token[-1],
                "guide": snap["guide"],
                "review": reviewed["sequence"],
                "claims": claims,
                "document_reviews": snap["reviews"],
                "split": state["split"]["sequence"] if state["split"] else None,
                "prior_referral": prior["sequence"] if prior else None,
                "assessment": assessment,
                "report": report["sequence"] if report else None,
                "manual_reason": None if available else manual_reason,
                "request": facts["requests"][line],
            }
            details = {
                "action": action,
                "line": line,
                "role": roles[actor],
                "reason": rationale(why),
                "recipient": recipient,
                "recipient_role": roles.get(recipient),
                "decline_grant": grant,
                "evidence": evidence,
            }
            event = self.s._event(self.case, token[3], "decision", actor, details)
            self.s.query(
                """INSERT INTO policy_links(workspace,case_id) VALUES (%s,%s)
                 ON CONFLICT DO NOTHING""",
                self.case,
            )
            policy = self.s.query(
                "SELECT policy_id FROM policy_links WHERE workspace=%s AND case_id=%s",
                self.case,
            ).fetchone()
            self._log(
                token[3],
                "policy_recorded",
                "policy_stand_in",
                policy_id=str(policy["policy_id"]),
                decision=event,
                actor_id=actor,
                action=action,
                line=line,
                reference=snap["subject"].split(" | ")[0],
                recipient=recipient,
                verified_usd=assessment["known_usd"]
                if assessment["complete_inventory"] and facts.get("values_verified")
                else None,
            )
            return event

    def inspections(self, actor):
        return self.s.query(
            """SELECT decision,completed::text FROM decision_inspections
               WHERE workspace=%s AND case_id=%s AND actor=%s ORDER BY completed""",
            self.case,
            actor,
        ).fetchall()

    def finish_inspection(self, actor, sequence):
        with self.s.db.transaction():
            allowed = self.s.query(
                """SELECT 1 FROM events e JOIN staff s ON s.workspace=e.workspace
                WHERE e.workspace=%s AND e.case_id=%s AND e.sequence=%s AND e.kind='decision'
                AND s.id=%s AND s.role='audit'""",
                self.case,
                sequence,
                actor,
            ).fetchone()
            require(allowed, "Select a decision as a compliance reviewer")
            self.s.query(
                """INSERT INTO decision_inspections(workspace,case_id,decision,actor)
                VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                self.case,
                sequence,
                actor,
            )
            return self.inspections(actor)

    def audit(self, actor, sequence):
        """Reconstruct from immutable evidence and only the events seen at the time."""
        staff = self.s.query(
            "SELECT role FROM staff WHERE workspace=%s AND id=%s", actor
        ).fetchone()
        require(
            staff and staff["role"] in ("audit", "underwriter", "senior", "cuo"),
            "Review access required",
        )
        events = self._history()
        decision = next(
            (
                e
                for e in events
                if e["kind"] == "decision" and e["sequence"] == sequence
            ),
            None,
        )
        require(decision, "Unknown decision")
        ev = decision["details"]["evidence"]
        history = [e for e in events if e["sequence"] <= ev["sequence"]]
        lookup = {e["sequence"]: e for e in history}
        guide = self.s.db.execute(
            "SELECT body FROM guides WHERE version=%s", (ev["guide"],)
        ).fetchone()
        return {
            "decision": decision,
            "review": lookup[ev["review"]],
            "recommendation": lookup.get(ev["report"]),
            "guide": guide["body"],
            "messages": self.s.packet(self.case, ev["revision"]),
            "history": history,
            "deliveries": self.s.query(
                """SELECT actor,revision,operation_id,channel,sent::text,payload
                      FROM deliveries WHERE workspace=%s AND case_id=%s AND operation_id=ANY(%s)
                      ORDER BY sent,operation_id""",
                self.case,
                [
                    e["details"]["operation"]
                    for e in history
                    if "operation" in e["details"]
                ],
            ).fetchall(),
            "policy": next(
                e
                for e in events
                if e["kind"] == "policy_recorded"
                and e["details"]["decision"] == sequence
            ),
        }


def decline_grant(role, line, prior, assessment):
    """Demo R1 addendum. A senior may decline a confirmed, referred GL exception."""
    require(
        role == "senior"
        and "decline" in GUIDE["grants"][role]
        and prior
        and prior["accepted"]
        and line in ("gl", "package"),
        "Senior decline delegation requires an accepted GL or package referral",
    )
    old = prior["details"]["evidence"]["assessment"]["issues"]
    grounds = [
        i
        for i in assessment["issues"]
        if i["kind"] == "mandatory_referral" and i["rule"] in ("G1", "G2") and i in old
    ]
    require(grounds, "Confirm the same referred GL exception")
    return {"version": "demo-r1-01", "grounds": grounds}
