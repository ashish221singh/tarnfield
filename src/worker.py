"""Hosted job consumer. Only this process needs a Studio credential."""

import json
import logging
import os
import signal
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from . import jobs
from .store import connect, initialize

log = logging.getLogger(__name__)


def dispatch(db, row, report):
    from .app import app, process_action, process_intake, process_question

    with app.app_context():
        if row["kind"] == "intake":
            return process_intake(db, row, report)
        body = json.loads(row["message"])
        args = (row["ref"], body, row["actor"])
        if row["kind"] == "reply" and body.get("command") == "reply":
            report("matching")
            process_action(*args, report, workspace=row["workspace"])
        elif row["kind"] == "copilot":
            reply = process_question(*args, row["workspace"], report)
            return reply.get_json()["turns"][0]["turn"]
        else:
            raise ValueError("Unsupported task")


def run(number):
    start = time.monotonic()
    try:
        jobs._execute(number, dispatch, recovering=True)
        log.info("job=%s finished elapsed=%.2f", number, time.monotonic() - start)
    except Exception as exc:  # noqa: BLE001 - isolate jobs and redact provider text
        log.error("job=%s error=%s", number, type(exc).__name__)


def log_recent_usage(db):
    """Aggregate local cost drivers and gate outcomes. Never log case content."""
    counts, limit = jobs.daily_usage(db)
    log.info(
        "studio_day utc=%s used=%s limit=%s", counts["utc_day"], counts["total"], limit
    )
    # Count inspection backlogs separately from underwriting completion.
    # A split file can have multiple decisions and only one sign-off.
    for row in db.execute(
        """WITH recent AS (
            SELECT DISTINCT workspace,case_id FROM decision_inspections
            WHERE completed >= now() - interval '1 hour'
        ), progress AS (
            SELECT count(*) AS decisions, count(i.decision) AS inspected
            FROM recent JOIN events e USING(workspace,case_id)
            LEFT JOIN decision_inspections i ON i.workspace=e.workspace
              AND i.case_id=e.case_id AND i.decision=e.sequence
            WHERE e.kind='decision' GROUP BY e.workspace,e.case_id
        ) SELECT decisions, inspected, count(*) AS files
          FROM progress GROUP BY decisions, inspected"""
    ):
        log.info(
            "inspection_hour inspected=%s decisions=%s files=%s",
            row["inspected"],
            row["decisions"],
            row["files"],
        )
    for row in db.execute(
        """SELECT kind, count(DISTINCT job) AS jobs, count(*) AS attempts
        FROM execution_usage JOIN intake_jobs ON job=id
        WHERE started >= now() - interval '1 hour' GROUP BY kind"""
    ):
        log.info(
            "studio_hour kind=%s jobs=%s attempts=%s",
            row["kind"],
            row["jobs"],
            row["attempts"],
        )
    for row in db.execute(
        """SELECT to_char(created AT TIME ZONE 'UTC','HH24:MI') AS minute,
            CASE WHEN details->>'reason' ~ '^[a-z_]{1,50}$'
                THEN details->>'reason' ELSE 'unknown' END AS outcome, count(*) AS total
        FROM events WHERE created >= now() - interval '1 hour'
        AND kind='agent_report' GROUP BY 1,2 ORDER BY 1 DESC LIMIT 60"""
    ):
        log.info(
            "studio_gate utc=%s reason=%s count=%s",
            row["minute"],
            row["outcome"],
            row["total"],
        )


def main():
    if os.getenv("TARNFIELD_HOSTED") != "1":
        raise RuntimeError("Use the hosted database only")
    os.environ["TARNFIELD_WORKER"] = "1"
    from .app import RUNS

    if RUNS and (
        not os.getenv("LYZR_API_KEY")
        or any(int(os.getenv(k, "0")) <= 0 for k in ("WORKSPACE_RUNS", "DAILY_RUNS"))
    ):
        raise RuntimeError("Configure worker execution limits and Studio credentials")
    logging.basicConfig(level=logging.INFO)
    stopping = Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    current = {}
    with connect() as db, ThreadPoolExecutor(max_workers=2) as pool:
        initialize(db)
        if RUNS:
            log_recent_usage(db)
        while not stopping.is_set():
            db.execute(
                """INSERT INTO worker_health(live) VALUES(%s)
                ON CONFLICT(singleton) DO UPDATE SET seen=clock_timestamp(),live=EXCLUDED.live""",
                (RUNS,),
            )
            current = {k: v for k, v in current.items() if not v.done()}
            if RUNS and len(current) < 2:
                for row in db.execute(
                    """SELECT id FROM intake_jobs
                        WHERE status IN ('queued','running') AND NOT(id=ANY(%s))
                        ORDER BY id LIMIT %s""",
                    (list(current), 2 - len(current)),
                ):
                    current[row["id"]] = pool.submit(run, row["id"])
            stopping.wait(1)


if __name__ == "__main__":
    main()
