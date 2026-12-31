"""Session-isolated synthetic demo. No public or external mail delivery."""

import hashlib
import json
import os
import secrets
from io import BytesIO
from subprocess import SubprocessError
from threading import BoundedSemaphore
from uuid import UUID, uuid4

import psycopg
from flask import Flask, abort, jsonify, request, send_file, session

from . import copilot, jobs, studio, uploads
from . import intake as evidence_hints
from .demo import recorded, seed
from .desk import PEOPLE, candidates, describe, roster
from .discussion import TOPICS, discuss
from .reader import reader_input
from .rules import GUIDES
from .scenarios import STORIES, library, original, replies, reply_bytes
from .store import ROOT, Store, connect, initialize
from .workflow import QUESTIONS, Workflow, require

app = Flask(__name__, static_folder=str(ROOT / "web"), static_url_path="")
app.config.update(
    # Only the operator can enable paid traffic on this private desk.
    LIVE_QUESTIONS=os.environ.get(
        "TARNFIELD_LIVE_QUESTIONS",
        "1" if (ROOT / ".local/live-questions").is_file() else "0",
    )
    == "1",
    SEEDED_DEMO=os.environ.get("TARNFIELD_SAMPLE_FIXTURES") == "1",
    LIVE_REPLIES=os.environ.get(
        "TARNFIELD_LIVE_REPLIES",
        "0" if os.environ.get("TARNFIELD_SAMPLE_FIXTURES") == "1" else "1",
    )
    == "1",
    MAX_CONTENT_LENGTH=64 * 1024,
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_NAME="tarnfield_demo",
    TRUSTED_HOSTS=["localhost", "127.0.0.1"],
)
HOSTED = os.getenv("TARNFIELD_HOSTED") == "1"
PUBLIC = HOSTED and os.getenv("TARNFIELD_PUBLIC") == "1"
WORKER = os.getenv("TARNFIELD_WORKER") == "1"
RUNS = os.getenv("TARNFIELD_RUNS") == "1"
if HOSTED:
    if not os.getenv("DATABASE_URL"):
        raise RuntimeError("Provide a dedicated DATABASE_URL")
    if not WORKER:
        if os.getenv("LYZR_API_KEY"):
            raise RuntimeError("Only the worker may receive a Studio key")
        host = os.getenv("RENDER_EXTERNAL_HOSTNAME") or os.environ["PUBLIC_HOST"]
        invite = os.getenv("TARNFIELD_INVITE", "")
        if (
            (not PUBLIC and len(invite) < 32)
            or len(os.getenv("TARNFIELD_SECRET", "")) < 32
            or not invite.isascii()
            or invite == os.environ.get("TARNFIELD_SECRET")
        ):
            raise RuntimeError(
                "Generate independent long invite and session credentials"
            )
        access = hashlib.sha256(invite.encode()).hexdigest()
        app.config.update(
            TRUSTED_HOSTS=[host],
            SESSION_COOKIE_SECURE=True,
            SESSION_COOKIE_NAME="__Host-tarnfield_public"
            if PUBLIC
            else "__Host-tarnfield",
            SESSION_COOKIE_SAMESITE="Lax",
        )
    if not RUNS:
        os.environ["TARNFIELD_OFFLINE"] = "1"
    elif (
        os.getenv("TARNFIELD_OFFLINE") == "1" or os.getenv("TARNFIELD_REHEARSAL") == "1"
    ):
        raise RuntimeError("Conflicting hosted settings")
    app.config.update(LIVE_QUESTIONS=RUNS, LIVE_REPLIES=RUNS, SEEDED_DEMO=False)

REHEARSAL = os.getenv("TARNFIELD_REHEARSAL") == "1"
if REHEARSAL:
    app.config.update(
        LIVE_QUESTIONS=False,
        LIVE_REPLIES=False,
        SEEDED_DEMO=True,
        SESSION_COOKIE_NAME="__Host-tarnfield_rehearsal"
        if HOSTED
        else "tarnfield_rehearsal",
    )
app.json.sort_keys = False


def session_secret():
    if WORKER:
        return secrets.token_bytes(32)
    if os.environ.get("TARNFIELD_SECRET"):
        return os.environ["TARNFIELD_SECRET"]
    path = ROOT / ".local/desk-session.key"
    path.parent.mkdir(mode=0o700, exist_ok=True)
    if not path.exists():
        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
        ) as key:
            key.write(secrets.token_bytes(32))
    return path.read_bytes()


app.secret_key = session_secret()
live_lock = BoundedSemaphore(3)
upload_lock = BoundedSemaphore(1)


@app.before_request
def local_only():
    if HOSTED and request.path not in ("/healthz", "/readyz"):
        if WORKER:
            abort(403)
        if not request.is_secure:
            abort(403)
        if (
            request.path.startswith("/api/")
            and request.path != "/api/access"
            and not PUBLIC
            and session.get("access") != access
        ):
            return jsonify(
                error="Open your private invitation link to use this workspace."
            ), 401
    uploading = request.method == "POST" and request.path == "/api/upload"
    if uploading:
        # Reject oversized requests even before the multipart parser opens files.
        if (
            request.content_length is not None
            and request.content_length > 10 * 1024 * 1024
        ):
            abort(413)
        request.max_content_length = 10 * 1024 * 1024
        request.max_form_parts = 8
    if request.method == "POST" and (
        (
            request.mimetype != "multipart/form-data"
            if uploading
            else not request.is_json
        )
        or request.headers.get("X-Tarnfield") != "demo"
        or request.headers.get("Origin", request.host_url.rstrip("/"))
        != request.host_url.rstrip("/")
    ):
        abort(403)
    if (
        request.method == "POST"
        and not uploading
        and not isinstance(request.get_json(), dict)
    ):
        abort(400)
    if (
        request.path.startswith("/api/")
        and request.path not in ("/api/start", "/api/access")
        and "ws" not in session
    ):
        return jsonify(error="Reopen the demo to start a workspace."), 401


@app.after_request
def private(response):
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.errorhandler(ValueError)
def bad(e):
    return jsonify(error=str(e)[:240]), 409


@app.errorhandler(psycopg.Error)
def db_error(e):
    return jsonify(
        error="Nothing was saved. Refresh and review the current record."
    ), 409


def selected(s, ref):
    row = next((r for r in roster(s) if r["subject"].split(" | ")[0] == ref), None)
    if not row:
        abort(404)
    return row


def enabled(feature):
    if HOSTED:
        return app.config[feature] and RUNS
    return app.config[feature] and bool(
        os.environ.get("LYZR_API_KEY") or (ROOT / ".local/lyzr.key").is_file()
    )


@app.post("/api/access")
def enter():
    if not HOSTED:
        abort(404)
    if PUBLIC:
        return jsonify(ok=True)
    supplied = request.get_json().get("invite")
    if not isinstance(supplied, str) or not secrets.compare_digest(
        supplied.encode(), invite.encode()
    ):
        abort(403)
    if session.get("access") != access:
        session.clear()
        session["access"] = access
    return jsonify(ok=True)


@app.get("/healthz")
@app.get("/readyz")
def health():
    with connect() as db:
        db.execute("SELECT 1")
        if request.path == "/readyz" and HOSTED and RUNS and not jobs.healthy(db):
            return jsonify(ok=False), 503
    return jsonify(ok=True)


def pending(s):
    row = s.db.execute(
        """SELECT id,kind,ref FROM intake_jobs WHERE workspace=%s
        AND status IN ('queued','running') AND kind <> 'intake'""",
        (s.ws,),
    ).fetchone()
    return row


def queue(s, actor):
    return {
        "actor": actor,
        "library": [] if app.config["SEEDED_DEMO"] else library(),
        "intake": jobs.active(s.db, s.ws, intake_only=True),
        "pending": pending(s) if HOSTED else None,
        "uploadOnly": not app.config["SEEDED_DEMO"] and not STORIES,
        "people": PEOPLE,
        "teamTopics": TOPICS,
        "questions": {k: q[1] for k, q in QUESTIONS.items()},
        "rehearsal": REHEARSAL,
        "interpretation": enabled("LIVE_QUESTIONS"),
        "liveReplies": enabled("LIVE_REPLIES"),
        "items": [describe(s, r, actor) for r in roster(s)],
    }


@app.route("/")
def home():
    return app.send_static_file("index.html")


@app.get("/guide")
def guide():
    version = request.args.get("version", "v4")
    if version not in GUIDES:
        abort(404)
    return send_file(ROOT / f"config/Tarnfield-guide-{version}.pdf")


@app.post("/api/start")
def start():
    b = request.get_json()
    with connect() as db:
        if not HOSTED:
            initialize(db)
        with db.transaction():
            mode = "fixtures" if app.config["SEEDED_DEMO"] else "live-intake"
            fresh = (
                "ws" not in session
                or session.get("mode") != mode
                or b.get("fresh") is True
            )
            if fresh:
                require(
                    not jobs.active(db, session.get("ws")),
                    "Wait for the current submission to finish.",
                )
            ws = "desk-" + uuid4().hex if fresh else session["ws"]
            actor = "sarah" if fresh else session["actor"]
            s = Store(db, ws)
            if fresh and app.config["SEEDED_DEMO"]:
                seed(s)
                recorded(s)
            if HOSTED and b.get("actor", actor) != actor:
                require(
                    not jobs.active(db, ws),
                    "Wait for the current run before changing roles.",
                )
            if "actor" in b:
                require(b["actor"] in PEOPLE, "Choose a demo profile")
                actor = b["actor"]
            data = queue(s, actor)
        session.update(ws=ws, actor=actor, mode=mode)
        session.permanent = True
        return jsonify(data)


@app.get("/api/intake")
def intake_status():
    with connect() as db:
        latest = db.execute(
            """SELECT ref,status,progress FROM intake_jobs WHERE workspace=%s AND kind='intake'
            ORDER BY id DESC LIMIT 1""",
            (session["ws"],),
        ).fetchone()
        if (
            HOSTED
            and latest
            and latest["status"] in ("running", "queued")
            and not jobs.healthy(db)
        ):
            return jsonify(
                error="Processing is delayed. Refresh later to check this run."
            ), 503
        if HOSTED and latest and latest["status"] in ("failed", "interrupted"):
            return jsonify(intake=None, failed=latest["ref"], error=job_error(latest))
        if (
            latest
            and latest["status"] == "failed"
            and latest["progress"] == {"error": studio.NO_CREDITS}
        ):
            return jsonify(intake=None, failed=latest["ref"], error=studio.NO_CREDITS)
        return jsonify(
            intake=latest["progress"]
            if latest and latest["status"] in ("queued", "running")
            else None
        )


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="Use up to three documents, each no larger than 3 MB."), 413


@app.post("/api/upload")
@app.post("/api/intake")
def intake():
    """Publish a broker message and its verified SuperFlow result atomically."""
    uploading = request.path == "/api/upload"
    ref = None if uploading else request.get_json().get("sample")
    ws = session["ws"]
    require(
        session.get("mode") == "live-intake"
        and (uploading or (isinstance(ref, str) and ref in STORIES)),
        "Choose an available sample.",
    )
    indexed = None
    if uploading:
        require(
            upload_lock.acquire(False),
            "Another upload is being read. Try again shortly.",
        )
        try:
            ref, raw, indexed = uploads.unpack(request.form, request.files)
        finally:
            upload_lock.release()
    else:
        raw = original(ref)
    status = {"id": ref, "stage": "receive"}
    if uploading:
        status["upload"] = {
            "name": request.form["applicant"],
            "files": [f.filename for f in request.files.getlist("documents")],
        }
    if HOSTED:
        require(RUNS, "Live analysis is disabled in this environment.")
        with connect() as db:
            require(
                not any(
                    r["subject"].split(" | ")[0] == ref for r in roster(Store(db, ws))
                ),
                "This submission is already in the queue.",
            )
    job = jobs.enqueue(ws, ref, raw, indexed, status, require_worker=HOSTED)
    if HOSTED:
        return jsonify(id=ref, task=job), 202
    return jsonify(jobs.run(job, process_intake))


def process_intake(db, row, progress):
    ws, ref, raw, indexed = (
        row["workspace"],
        row["ref"],
        row["message"],
        row["exhibits"],
    )
    uploading = indexed is not None
    s = Store(db, ws)
    s.query("SELECT id FROM workspaces WHERE id=%s FOR NO KEY UPDATE")
    require(
        all(r["subject"].split(" | ")[0] != ref for r in roster(s)),
        "This submission is already in the queue. Refresh to open it.",
    )
    case, rev = s.ingest(raw, indexed=indexed)
    if uploading:
        require(
            len(json.dumps(reader_input(s.snapshot(case, rev)))) < 95000,
            "Reduce the number of rows or pages before running analysis.",
        )
    progress("prepare")
    try:
        result = studio.trial(s, case, rev, report=progress)
        if result["reason"] == "execution_failed":
            raise RuntimeError("Execution failed")
        # A verified withholding route is a completed run. A transport
        # failure or an unverified result must never publish a case.
        report = Workflow(s, case).view(rev)["recommendation"]
        if not report or not report["details"].get("execution_id"):
            raise ValueError("Missing execution record")
    except jobs.LimitReached:
        raise
    except studio.CapacityError:
        raise ValueError(studio.NO_CREDITS) from None
    except (
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        SubprocessError,
    ) as exc:
        raise ValueError(
            "Analysis couldn’t finish. No case was added. Try again later."
        ) from exc
    if uploading:
        describe(s, selected(s, ref), "sarah", True)
    return {"id": ref, "ready": result["ready"]}


@app.get("/api/files/<ref>")
def detail(ref):
    with connect() as db, db.transaction():
        s = Store(db, session["ws"])
        return jsonify(describe(s, selected(s, ref), session["actor"], True))


def schedule(ref, body, kind):
    require(
        RUNS and session["actor"] == body.get("actor"), "Check the current profile."
    )
    job = body.get("job")
    require(isinstance(job, str) and str(UUID(job)) == job, "Invalid request ID")
    with connect() as db:
        selected(Store(db, session["ws"]), ref)
    number = jobs.enqueue(
        session["ws"],
        ref,
        json.dumps(body).encode(),
        None,
        {"stage": "queued"},
        kind=kind,
        actor=session["actor"],
        client_id=job,
        require_worker=True,
    )
    return jsonify(task=number), 202


def stages_for(ref, job, kind):
    with connect() as db:
        row = db.execute(
            """SELECT stages FROM intake_jobs WHERE workspace=%s AND actor=%s AND ref=%s
            AND client_id=%s AND kind=%s""",
            (session["ws"], session["actor"], ref, job, kind),
        ).fetchone()
    return jsonify(stages=row["stages"] if row else [])


def job_error(row):
    if row["status"] == "interrupted":
        return (
            "Processing was interrupted. Check the latest record before trying again."
        )
    return (row["progress"] or {}).get(
        "error"
    ) or "Processing couldn’t finish. Refresh and check the case before retrying."


@app.get("/api/tasks/<int:number>")
def task_status(number):
    actor = session["actor"]
    with connect() as db:
        row = db.execute(
            """SELECT status,progress,ref,kind,stages FROM intake_jobs WHERE id=%s
            AND workspace=%s AND (actor IS NULL OR actor=%s)""",
            (number, session["ws"], actor),
        ).fetchone()
        if not row or not HOSTED:
            abort(404)
        if row["status"] in ("queued", "running"):
            if not jobs.healthy(db):
                return jsonify(
                    error="Processing is delayed. Refresh later to check this run."
                ), 503
            return jsonify(task=number, stage=row["progress"]["stage"]), 202
        if row["status"] != "done":
            return jsonify(error=job_error(row)), 409
        if row["kind"] == "intake":
            return jsonify(id=row["ref"])
        s = Store(db, session["ws"])
        file = describe(s, selected(s, row["ref"]), actor, True)
        if row["kind"] == "copilot":
            if (
                not file.get("copilot")
                or file["copilot"][0]["turn"] != row["progress"]["turn"]
            ):
                return jsonify(
                    error="The case has changed. Refresh to see the latest review."
                ), 409
            return jsonify(turns=file["copilot"], stages=["evidence", *row["stages"]])
        return jsonify(queue=queue(s, actor), file=file)


# Local single-process desk. Only progress labels, never intermediate model text.
_progress = {}


@app.get("/api/files/<ref>/reply/progress/<uuid:job>")
def reply_progress(ref, job):
    if HOSTED:
        return stages_for(ref, job, "reply")
    key = ("reply", session["ws"], session["actor"], ref, str(job))
    return jsonify(stages=list(_progress.get(key, ())))


@app.get("/api/files/<ref>/copilot/progress/<uuid:job>")
def question_progress(ref, job):
    if HOSTED:
        return stages_for(ref, job, "copilot")
    key = (session["ws"], session["actor"], ref, str(job))
    return jsonify(stages=list(_progress.get(key, ())))


@app.post("/api/files/<ref>/copilot")
def question(ref):
    b = request.get_json()
    actor = session["actor"]
    if HOSTED:
        return schedule(ref, b, "copilot")
    return process_question(ref, b, actor, session["ws"])


def process_question(ref, b, actor, workspace, report=None):
    require(
        actor in PEOPLE and b.get("actor") == actor,
        "Check the reviewer profile.",
    )
    require(
        enabled("LIVE_QUESTIONS"), "Search the submission documents for this question."
    )
    q = b.get("question")
    require(
        isinstance(q, str) and 0 < len(q.strip()) <= 500 and "\x00" not in q,
        "Enter a question up to 500 characters.",
    )
    # A local lookup can clarify the follow-up, but cannot serve as evidence.
    lookup = b.get("recentLookup")
    if lookup is not None:
        require(
            isinstance(lookup, str)
            and 0 < len(lookup.strip()) <= 500
            and "\x00" not in lookup,
            "Invalid previous question.",
        )
    job = b.get("job")
    if job is not None:
        require(
            isinstance(job, str) and len(job) == 36 and str(UUID(job)) == job,
            "Invalid request ID",
        )
    key = (workspace, actor, ref, job)
    require(
        live_lock.acquire(False),
        "An analysis is already in progress. Try again when it finishes.",
    )
    stages = ["evidence"]
    if job:
        _progress[key] = stages
    try:
        with connect() as db:
            s = Store(db, workspace)

            def current():
                s.query("SELECT id FROM workspaces WHERE id=%s FOR UPDATE")
                row = selected(s, ref)
                snap = s.snapshot(row["id"], row["revision"])
                token = Workflow(s, row["id"])._state(snap)["snapshot"]
                require(
                    token == b.get("snapshot"),
                    "File changed. Refresh before asking about the updated evidence.",
                )
                prior = copilot.turns(s, token, actor)
                require(
                    b.get("lastTurn") == (prior[0]["turn"] if prior else 0),
                    "Conversation changed. Refresh this file.",
                )
                return row, snap, token, prior

            with db.transaction():
                row, snap, token, prior = current()
                file = describe(s, row, actor, True)
                packet = copilot.packet(snap, file, actor, q.strip(), prior, store=s)
                if lookup:
                    packet["previous"].append(
                        {"question": lookup.strip(), "answer": ""}
                    )
            try:
                rid, checked = (
                    copilot.execute(packet, report=report or stages.append)
                    if job
                    else copilot.execute(packet)
                )
            except jobs.LimitReached:
                raise
            except studio.CapacityError:
                raise ValueError(studio.NO_CREDITS) from None
            except (
                RuntimeError,
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                IndexError,
                OSError,
                SubprocessError,
            ):
                raise ValueError(
                    "I couldn’t verify an answer. You can still search the documents."
                ) from None
            if checked.get("reason") == "credits_exhausted":
                raise ValueError(studio.NO_CREDITS)
            with db.transaction():
                current()
                copilot.save(s, token, actor, packet, rid, checked)
                return jsonify(turns=copilot.turns(s, token, actor), stages=stages)
    finally:
        _progress.pop(key, None)
        live_lock.release()


@app.get("/api/files/<ref>/document/<int:rev>/<int:ordinal>")
def document(ref, rev, ordinal):
    with connect() as db:
        s = Store(db, session["ws"])
        row = selected(s, ref)
        doc = s.query(
            """SELECT filename,original FROM documents WHERE workspace=%s AND
            case_id=%s AND revision=%s AND ordinal=%s""",
            row["id"],
            rev,
            ordinal,
        ).fetchone()
        if not doc:
            abort(404)
        return send_file(
            BytesIO(doc["original"]),
            download_name=doc["filename"],
            as_attachment=bool(s.snapshot(row["id"], row["revision"]).get("upload")),
        )


@app.get("/api/files/<ref>/audit/<int:sequence>")
def audit(ref, sequence):
    with connect() as db:
        s = Store(db, session["ws"])
        w = Workflow(s, selected(s, ref)["id"])
        return jsonify(w.audit(session["actor"], sequence))


@app.post("/api/files/<ref>/audit/<int:sequence>/finish")
def finish_inspection(ref, sequence):
    actor = session["actor"]
    require(request.get_json().get("actor") == actor, "Refresh the reviewer profile")
    with connect() as db:
        s = Store(db, session["ws"])
        w = Workflow(s, selected(s, ref)["id"])
        w.finish_inspection(actor, sequence)
        return jsonify(
            file=describe(s, selected(s, ref), actor, True), queue=queue(s, actor)
        )


def review(w, state, actor, snap, b):
    """Rebuild the attestation from selected sources. Dollar amounts never come from the UI."""
    rev = snap["revision"]
    a = w.s.assess(w.case, rev)["exhibits"]
    schedule = b["schedule"]
    rows = a["schedules"][schedule]
    report = b.get("report")
    require(b.get("identity") is True, "Confirm applicant and requested scope")
    require(b.get("scope") in ("package", "independent"), "Select the coverage scope")
    require(
        isinstance(b["uses"], list) and len(b["uses"]) == len(rows),
        "Check each building use",
    )
    facts = {
        "identity_verified": True,
        "industry": b["industry"],
        "installer": b["installer"],
        "scope": b["scope"],
        "requests": b["requests"],
        "schedule": schedule,
        "values_verified": b.get("values") is True,
        "uses": {r["source"]: u for r, u in zip(rows, b["uses"])},
    }
    if facts["values_verified"]:
        facts["inventory"] = [[r["address"], r["building"]] for r in rows]
    if report:
        require(report in a["reports"], "Select a current report")
        facts.update(
            report=report,
            gl_loss_review=b.get("loss") is True,
            property_loss_review=b.get("loss") is True,
        )
    sources = [
        e["source_id"]
        for e in reader_input(snap)["sources"]
        if e["kind"] == "email"
        or e["kind"] in ("page", "sheet")
        and e["source_id"].split("-p")[0] in (a["form"], schedule, report)
    ]
    w.review(state["snapshot"], actor, facts, sources, b["why"])


def change(w, snap, v, actor, ref, b):
    op = b["command"]
    token = v["snapshot"]
    rev = snap["revision"]
    if snap.get("upload", {}).get("mode") == "source_review":
        uploads.handoff(w, actor, op, b)
        return
    if op in ("team_question", "team_reply", "team_closed"):
        discuss(w, snap, actor, b, PEOPLE)
    elif op == "reply":
        require(actor == "sarah", "Switch to Sarah to match a sample reply")
        key = b["reply"]
        require(
            key in replies(ref, snap), "This reply does not match the current thread"
        )
        return w.s.ingest(
            reply_bytes(ref, snap, key), case=w.case, expected=rev, confirmed=True
        )
    elif op == "ask":
        w.ask(token, actor, b["topics"], b["operation"])
    elif op == "resolve":
        require(
            b["source"] in candidates(snap, v["questions"]).get(b["topic"], {}),
            "Use a later reply that addresses this specific question.",
        )
        w.resolve(token, actor, b["topic"], b["source"], b["why"])
    elif op == "replace":
        match = evidence_hints.replacement(snap)
        require(
            match and actor == snap["assistant"],
            "Check the replacement and role",
        )
        for line in ["property", "gl"]:
            w.s.review_document(
                w.case,
                rev,
                match[0],
                line,
                actor,
                "replaced",
                b["why"],
                replacement=match[1],
            )
    elif op == "review":
        review(w, v, actor, snap, b)
    elif op == "split":
        instruction = evidence_hints.split_instruction(snap["messages"])
        require(
            instruction,
            "Confirm permission with the broker before separating coverage.",
        )
        w.approve_split(token, actor, instruction["email"], b["excerpt"], b["why"])
    elif op == "accept":
        w.accept(token, actor, b["line"], b["why"])
    elif op == "respond":
        w.respond(token, actor, b["line"], b["operation"])
    elif op == "decide":
        advice = (v["recommendation"] or {}).get("details", {})
        manual = None if advice.get("handoff") else b.get("manual")
        w.decide(
            token,
            actor,
            b["line"],
            b["action"],
            b["why"],
            recipient=b.get("recipient"),
            manual_reason=manual,
        )
    else:
        abort(400)


@app.post("/api/files/<ref>")
def action(ref):
    b = request.get_json()
    actor = session["actor"]
    require(b.get("actor") == actor, "Profile changed. Refresh before continuing.")
    if HOSTED:
        require(b.get("command") != "live", "Use the submission picker.")
        if b.get("command") == "reply" and RUNS:
            return schedule(ref, b, "reply")
    if b.get("command") != "reply" or "job" not in b:
        return process_action(ref, b, actor, lambda stage: None)
    job = b["job"]
    require(
        isinstance(job, str) and len(job) == 36 and str(UUID(job)) == job,
        "Invalid request ID",
    )
    key = ("reply", session["ws"], actor, ref, job)
    stages = ["matching"]
    require(_progress.setdefault(key, stages) is stages, "Reply already processing")
    try:
        return process_action(ref, b, actor, stages.append)
    finally:
        _progress.pop(key, None)


def process_action(ref, b, actor, report, workspace=None):
    with connect() as db:
        s = Store(db, workspace or session["ws"])
        with db.transaction():
            s.query("SELECT id FROM workspaces WHERE id=%s FOR UPDATE")
            row = selected(s, ref)
            w = Workflow(s, row["id"])
            snap = s.snapshot(w.case, row["revision"])
            v = w._state(snap)
            require(
                b.get("snapshot") == v["snapshot"],
                "This file has changed. Refresh to review the latest evidence.",
            )
            explicit = b.get("command") == "live"
            revision = row["revision"]
            prepare = explicit
            if explicit:
                require(not REHEARSAL, "Live analysis is disabled in rehearsal.")
                require(
                    not snap.get("upload"),
                    "A submitted upload has already been analyzed.",
                )
                require(
                    actor in ("sarah", "morgan") and b.get("confirmed") is True,
                    "Confirm a live run",
                )
                require(not v["decisions"], "A decision has already been recorded")
            else:
                try:
                    incoming = change(w, snap, v, actor, ref, b)
                except (KeyError, TypeError, AttributeError, IndexError):
                    raise ValueError(
                        "Check the required fields and selected sources"
                    ) from None
                if incoming and incoming[1] > revision and enabled("LIVE_REPLIES"):
                    revision = incoming[1]
                    v = w.view(revision)
                    prepare = not v["decisions"] and not v["recommendation"]
        # Only analyse a newly committed reply. If busy, leave it for direct review.
        live = prepare and live_lock.acquire(False)
        if explicit:
            require(live, "An analysis is already in progress.")
        if prepare and not live:
            w.record_failure(
                {"snapshot": v["snapshot"]}, "busy-" + uuid4().hex, failure="agent_busy"
            )
        if live:
            try:
                report("saved")
                studio.trial(s, w.case, revision, expected=v["snapshot"], report=report)
            except (
                OSError,
                RuntimeError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                IndexError,
                SubprocessError,
            ) as exc:
                credit = isinstance(exc, studio.CapacityError)
                if w.view(revision)["snapshot"] == v["snapshot"]:
                    w.record_failure(
                        {"snapshot": v["snapshot"]},
                        "unavailable-" + uuid4().hex,
                        failure="credits_exhausted" if credit else "execution_failed",
                    )
                if explicit:
                    raise ValueError(
                        studio.NO_CREDITS
                        if credit
                        else "Analysis unavailable. Review the source documents."
                    ) from exc
            finally:
                live_lock.release()
        with db.transaction():
            return jsonify(
                queue=queue(s, actor), file=describe(s, selected(s, ref), actor, True)
            )


if __name__ == "__main__":
    from waitress import serve

    with connect() as db:
        initialize(db)
        if (
            not HOSTED
            and not app.config["SEEDED_DEMO"]
            and not any(
                os.getenv(key) == "1"
                for key in ("TARNFIELD_OFFLINE", "TARNFIELD_CONFIG_ONLY")
            )
        ):
            jobs.recover(db, process_intake)
    serve(
        app,
        host="0.0.0.0" if HOSTED else "127.0.0.1",
        port=int(os.environ.get("PORT", "8741")),
        # Hosted port is reachable only from the TLS-terminating proxy.
        trusted_proxy="*" if HOSTED else None,
        trusted_proxy_headers={"x-forwarded-proto"} if HOSTED else set(),
        threads=6,
        channel_timeout=300,
    )
