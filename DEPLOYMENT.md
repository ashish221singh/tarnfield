# Tarnfield assessment build

The Docker image runs the same Python and Node validators in the web service and the worker. PostgreSQL stores the source documents, job state, agent results, conversations and human decisions. The web service serves the UI and handles human actions. Only the worker needs access to the four Lyzr TEST workflows.

## Rehearse locally

Run these commands from the repository root with Docker Compose and Python 3 installed.

```sh
./scripts/local-build up -d --build
./scripts/local-build link
./scripts/local-build ps
./scripts/local-build stop
```

Open the link printed by the second command before stopping the stack. The local HTTPS proxy listens on localhost port 9443 and uses a local certificate authority. A browser that does not trust it may show a certificate warning. The database and app ports are private to Compose. Keep the generated credentials in the ignored .local directory. Stop and start preserve the volume. The original non-containerized local desk has its own database.

Rehearsal uses a separate cookie, sample inbox, recorded evidence for one exact input and local search. It disables Studio traffic. Never present this mode as live analysis.

## Public assessment on one instance

The public demo uses the Docker default command with a runtime override to the rehearsal settings. Set TARNFIELD_PUBLIC, TARNFIELD_COMBINED and TARNFIELD_RUNS to 1. Set TARNFIELD_REHEARSAL and TARNFIELD_OFFLINE to 0. Supply the private database URL, a random TARNFIELD_SECRET, and LYZR_API_KEY through the hosting environment. Set DAILY_RUNS and WORKSPACE_RUNS to 20 for a shared ceiling of 20 Studio dispatch attempts per UTC day. An optional DAILY_RUNS_OVERRIDE in YYYY-MM-DD:limit format replaces the shared ceiling only on that UTC date. It leaves per-workspace limits and existing usage intact. Use /readyz to check the database and worker. Never include credentials in the image, browser, or repository.

The supervisor starts two processes in the same container and exits if either stops. It removes the Studio credential from the web process and the session secret from the worker. They share a host and resource limits. Use separate services for stronger isolation. Free hosting can sleep during inactivity. No requests are replayed on wake after an interrupted dispatch. Public visitors share the budget and can exhaust it. Sessions use separate signed cookies for public, invited and rehearsal desks. A browser profile is a simulated workspace, not an authenticated identity. Use synthetic material only.

To disable new live work, drain active jobs, set TARNFIELD_COMBINED and TARNFIELD_RUNS to 0, remove the Studio credential, restore invitation settings and redeploy. The checked-in template is for rehearsal only. Do not sync it over a live configuration.

## Invitation-only assessment

The [free Render template](render.yaml) runs one Docker web service and a private PostgreSQL database in Oregon. The web service can sleep after 15 minutes without inbound traffic. The free database expires 30 days after creation. Check the expiry date before sharing. No Studio credentials or separate worker are needed for this rehearsal. Automatic deploys are off.

1. Use a clean repository containing this application alone. Keep the Docker build at the repository root. Keep the web port behind the HTTPS proxy. Waitress accepts the forwarded scheme from that proxy. Direct public origin access is outside this design.
2. The web service reads the provider hostname or PUBLIC_HOST, the assigned PORT, DATABASE_URL, TARNFIELD_SECRET and TARNFIELD_INVITE. Use independent random URL-safe values with at least 32 characters for the two secrets. Keep the Lyzr key off the web service.
3. The optional live worker runs `python -m src.worker` from the same commit. Both processes initialize the same schema under a PostgreSQL advisory lock. Use a direct database connection with session locks. Back up the database before upgrading. The application applies numbered migrations on startup.
4. Check /healthz for web and database availability and /readyz for database readiness. Live mode additionally requires a recent worker heartbeat. Verify that a clean browser cannot start a workspace without an invitation. The invitation URL is `https://HOST/#invite=TOKEN`. The browser removes the fragment and exchanges the token for a signed session. Rotate the invitation to invalidate existing access. Do not put the real URL in source code or recordings.
5. For a future live deployment only, obtain approval for hosting and inference, provision a separate worker using the same image and database, and set the worker's LYZR_API_KEY, DAILY_RUNS and WORKSPACE_RUNS. Both limits must be positive integers. Set TARNFIELD_RUNS to 1 on the worker first. After it starts, set TARNFIELD_REHEARSAL to 0 and TARNFIELD_RUNS to 1 on the web service. Remove TARNFIELD_OFFLINE on both services. Verify readiness again. Preserve these settings when syncing the Blueprint.
6. Start with one synthetic submission. Confirm the completed execution and source links, ask a Copilot question, simulate a broker response and inspect the new revision. Refresh mid-run. Verify the earlier record, question tracking, human approval, audit export and a second isolated browser. Test one unseen upload. Check provider usage before expanding access.

## Operating limits

- One active job per workspace. The worker admits two concurrent jobs. It retrieves work from PostgreSQL, records progress and clears queued input after claiming it. A lost claim is marked interrupted. Investigate provider status before retrying an interrupted request. There is no automatic replay of potentially billed work.
- Each workflow dispatch attempt reserves a slot before the network call. The limits reset at midnight UTC. Preparation, chat, independent review, correction and recheck each count separately. A fresh workspace resets its personal count. The global counter remains. These caps count attempts, not dollars or Studio credits. Set a separate provider spending limit if available.
- The shared invitation is a bearer credential. Anyone with it can create a fresh workspace and switch simulated roles. There is no enterprise identity verification. Use only synthetic or authorized de-identified material. Files and audit history persist across resets. Agree on retention, delete the assessment database when it is no longer needed, and check Studio retention separately.
- Health checks do not execute agents. Inspect worker logs for numeric job IDs and error types. Check pending jobs and dispatch counts with the read-only queries below. Avoid logging submission content, cookies, database URLs or secrets.

```sql
SELECT kind, status, count(*) FROM tarnfield.intake_jobs GROUP BY kind, status;
SELECT (started AT TIME ZONE 'UTC')::date AS day, count(*)
FROM tarnfield.execution_usage GROUP BY day ORDER BY day DESC;
```

## Recovery

Pause new requests before maintenance. Disable hosted runs on the web service, let active jobs finish, then disable runs on the worker. For rehearsal enable TARNFIELD_REHEARSAL on the web service. A dedicated rehearsal environment is preferable when keeping live sessions accessible. Roll back the web and worker to the same known-good build. Check migration compatibility before rollback and restore to a separate database if required. Verify health, access and original decision evidence before reopening. Never use a rollback to replay paid requests.
