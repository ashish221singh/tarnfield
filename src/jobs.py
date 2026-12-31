"""Durable intake admission. Never auto-repeat a possibly billed provider request."""

import os
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar

from psycopg.types.json import Jsonb

from .store import connect
from .studio import NO_CREDITS

_workers = ThreadPoolExecutor(max_workers=3, thread_name_prefix="intake")


_current = ContextVar("work", default=None)
LIMIT = "Today's demo limit has been reached. It resets at midnight UTC. Existing cases remain available."


def daily_limit(utc_day):
    """A dated ceiling expires at the same UTC boundary as the usage query."""
    base = int(os.getenv("DAILY_RUNS", "0"))
    day, _, limit = os.getenv("DAILY_RUNS_OVERRIDE", "").partition(":")
    if (
        base > 0
        and day == utc_day.isoformat()
        and limit.isascii()
        and limit.isdecimal()
        and len(limit) <= 9
    ):
        return int(limit)
    return base


def daily_usage(db, workspace=None):
    counts = db.execute(
        """SELECT (now() AT TIME ZONE 'UTC')::date AS utc_day, count(*) AS total,
        count(*) FILTER (WHERE workspace=%s) AS personal
        FROM execution_usage WHERE started >= date_trunc('day',now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'""",
        (workspace,),
    ).fetchone()
    return counts, daily_limit(counts["utc_day"])


def reserve():
    """Charge one dispatch attempt before network I/O. Never refund ambiguous failures."""
    work = _current.get()
    if not work or os.getenv("TARNFIELD_RUNS") != "1":
        raise RuntimeError("Execution disabled")
    _job, workspace = work
    with connect() as db, db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(7401,2)")
        counts, limit = daily_usage(db, workspace)
        if counts["total"] >= limit or counts["personal"] >= int(
            os.getenv("WORKSPACE_RUNS", "0")
        ):
            raise LimitReached(LIMIT)
        db.execute("INSERT INTO execution_usage(job,workspace) VALUES(%s,%s)", work)


def healthy(db):
    return bool(
        db.execute(
            """SELECT 1 FROM worker_health WHERE
        seen > now()-interval '30 seconds' AND live=%s""",
            (os.getenv("TARNFIELD_RUNS") == "1",),
        ).fetchone()
    )


class LimitReached(ValueError):
    pass


def active(db, workspace, *, intake_only=False):
    row = db.execute(
        "SELECT progress FROM intake_jobs WHERE workspace=%s AND status IN ('queued','running') AND (NOT %s OR kind='intake')",
        (workspace, intake_only),
    ).fetchone()
    return row["progress"] if row else None


def enqueue(
    workspace,
    ref,
    raw,
    indexed,
    progress,
    *,
    kind="intake",
    actor=None,
    client_id=None,
    require_worker=False,
):
    with connect() as db, db.transaction():
        if require_worker and not healthy(db):
            raise ValueError("Analysis is temporarily unavailable. Try again later.")
        if require_worker and os.getenv("TARNFIELD_PUBLIC") == "1":
            db.execute("SELECT pg_advisory_xact_lock(7401,3)")
            if (
                db.execute(
                    "SELECT count(*) AS n FROM intake_jobs WHERE status IN ('queued','running')"
                ).fetchone()["n"]
                >= 6
            ):
                raise ValueError("The demo is busy. Try again in a few minutes.")
            counts, limit = daily_usage(db)
            if counts["total"] >= limit:
                raise LimitReached(LIMIT)
        row = db.execute(
            """INSERT INTO intake_jobs(workspace,ref,status,message,exhibits,progress,kind,actor,client_id)
        VALUES(%s,%s,'queued',%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
            (
                workspace,
                ref,
                raw,
                Jsonb(indexed) if indexed is not None else None,
                Jsonb(progress),
                kind,
                actor,
                client_id,
            ),
        ).fetchone()
        if not row:
            raise ValueError("This workspace already has a submission in progress.")
        return row["id"]


def _execute(job, handler, recovering=False):
    # The session lock is released by PostgreSQL on process death.
    with connect() as control:
        if not control.execute(
            "SELECT pg_try_advisory_lock(%s) AS claimed", (-job,)
        ).fetchone()["claimed"]:
            if recovering:
                return
            raise ValueError(
                "Already processing this submission. Refresh to check its status."
            )
        row = control.execute(
            "SELECT * FROM intake_jobs WHERE id=%s", (job,)
        ).fetchone()
        if row["status"] == "running":
            control.execute(
                """UPDATE intake_jobs SET status='interrupted',progress=NULL,updated_at=clock_timestamp()
              WHERE id=%s AND status='running'""",
                (job,),
            )
            return
        if row["status"] != "queued":
            return
        control.execute(
            """UPDATE intake_jobs SET status='running',message=NULL,exhibits=NULL,
             updated_at=clock_timestamp() WHERE id=%s""",
            (job,),
        )

        def progress(stage):
            control.execute(
                "UPDATE intake_jobs SET progress=%s,stages=stages || %s::jsonb,updated_at=clock_timestamp() WHERE id=%s",
                (Jsonb(dict(row["progress"], stage=stage)), Jsonb([stage]), job),
            )

        try:
            with connect() as db, db.transaction():
                token = _current.set((job, row["workspace"]))
                try:
                    result = handler(db, row, progress)
                finally:
                    _current.reset(token)
                if not db.execute(
                    """UPDATE intake_jobs SET status='done',progress=%s,updated_at=clock_timestamp()
                    WHERE id=%s AND status='running'""",
                    (
                        Jsonb({"turn": result}) if row["kind"] == "copilot" else None,
                        job,
                    ),
                ).rowcount:
                    raise ValueError("Job ownership changed. Review before retrying.")
                return result
        except Exception as exc:
            # Allow a browser that refreshed during intake to recover this one
            # public error. Never persist provider messages or submission text.
            notice = (
                Jsonb({"error": str(exc)})
                if isinstance(exc, ValueError) and str(exc) in (NO_CREDITS, LIMIT)
                else None
            )
            control.execute(
                """UPDATE intake_jobs SET status='failed',progress=%s,updated_at=clock_timestamp()
                WHERE id=%s AND status='running'""",
                (notice, job),
            )
            raise


def run(job, handler):
    return _workers.submit(_execute, job, handler).result()


def recover(db, handler):
    """Only run on service boot. Lost in-flight work is isolated for operator review."""
    for row in db.execute(
        "SELECT id FROM intake_jobs WHERE status IN ('queued','running') ORDER BY id"
    ):
        _workers.submit(_execute, row["id"], handler, True)
