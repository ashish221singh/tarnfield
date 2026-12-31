# Development and operator guide

[Overview](../README.md) · [Underwriting rules and permissions](architecture.md#underwriting-assumptions) · [Verification](testing.md) · [Hosting](../DEPLOYMENT.md)

Run all commands from the repository root. Use fictional data. The local server binds to loopback and uses a PostgreSQL cluster in `.local/postgres` with a private socket. Keep it separate from operational databases. The [database script](../scripts/db) expects PostgreSQL 17 tools on your path.

## Start offline

Use Python 3.12, Node.js 22, uv and PostgreSQL 17. Run as a regular user.

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
./scripts/rehearse
```

[Open My work](http://127.0.0.1:8742/). Rehearsal uses a separate cookie, preloads the twelve earlier [v4 submissions](../samples-v4/) and checks the [recorded Elmstead result](../config/elmstead-recording.json) against the original inputs. Chat searches the file locally. Rehearsal disables Studio access and live job recovery. See the [walkthrough](../ASSESSMENT.md) for the reviewer steps.

Stop the server with Ctrl+C. Keep the local database running for CLI commands and tests. Stop it with `./scripts/db stop` after use.

## Live configuration

Live submission analysis, eligible new replies and questions can consume credits. Never use confidential material. Studio may retain execution data. If you only need the workflow, stay in rehearsal.

### Studio access

Use `./scripts/lyzr login` in an interactive terminal to supply the intended workspace key. The helper checks read access to the agent list and stores the key in plaintext at `.local/lyzr.key` with owner-only permissions. Git and the Docker build exclude that directory. Never share or archive it. Remove the file to clear the local key. Revoke compromised keys in Studio.

Run `./scripts/lyzr status` to repeat the read-only check. An exported `LYZR_API_KEY` takes precedence. This checks connectivity and credentials only. The following command checks the existing four workflows without requesting inference.

```sh
TARNFIELD_CONFIG_ONLY=1 .venv/bin/python -c 'from src import studio, copilot, reviewer, correction; studio.provision(require_full=True); copilot.provision(); reviewer.provision(); correction.provision()'
```

<details>
<summary>Provision a new authorized Studio workspace</summary>

These commands create managed agents and TEST drafts or upgrade a compatible intake draft. They change the workspace. The helpers reject mismatched configurations. Check the intended workspace and review the [graph code](../src/preparer.py) first.

```sh
TARNFIELD_CONFIG_ONLY=1 .venv/bin/python -c 'from src import preparer, copilot, reviewer, correction; preparer.install(create=True); copilot.provision(create=True); reviewer.provision(create=True); correction.provision(create=True)'
```

</details>

### Run the local desk

```sh
./scripts/start
```

Open [Tarnfield](http://127.0.0.1:8741/). The first session opens an empty workspace. Choose a sample to preview its email, attachments and available replies. Browsing the [v5 catalogue](../samples-v5/catalog.json) and reopening an existing case do not start inference. To rebuild the v5 exhibits locally, run `.venv/bin/python -m scripts.portfolio`.

- **Intake.** Run live analysis starts the Reader. If a check withholds advice, inspect the saved evidence. A failed intake can leave the queue unchanged. Refreshing during an active job reconnects to its progress. Check Studio before repeating interrupted work.
- **Chat.** `TARNFIELD_LIVE_QUESTIONS=1` enables live questions locally with credentials. The private marker `.local/live-questions` persists this choice. Set `TARNFIELD_LIVE_QUESTIONS=0` to override it. Stopping a wait in the browser may leave provider work in progress.
- **Replies.** With live access the desk analyzes eligible replies after saving them. Set `TARNFIELD_LIVE_REPLIES=0` to disable this locally. A busy or unavailable agent leaves the reply available for inspection. No automatic paid retry follows a transport failure.
- **Hosting.** The hosted worker uses `TARNFIELD_RUNS` for live work. The [deployment guide](../DEPLOYMENT.md) describes process separation, credentials and limits. The [usage counter](../src/jobs.py) covers hosted dispatches. Local Studio calls are outside that counter.

### Upload your own submission

In the sample picker select **Upload your own submission**. Enter the insured name, test broker address and message, then attach one to three documents. Each file may be up to 3 MiB. Use searchable PDFs with text on every page (up to 16 pages each), or single-sheet XLSX exports with literal values. Password-protected files, formulas and scans need a clean export. Large extracts may exceed the combined text budget. Run the analysis only if you can share the message, contact information, filenames and extracted content with Lyzr. All broker delivery is simulated.

The upload path works without the sample catalogue. If the catalogue is absent the live intake desk offers uploads only. Outside the configured guide period new uploads go to source review, with coverage decisions disabled. The server builds a submission from the supplied evidence. Reviewed data uses one of two paths.

- A supported application with matching identity, mapped operations and one reconciled schedule can enter the existing human workflow. A mapped format does not establish completeness or authority.
- Other readable layouts use the same Studio workflow for a cited source review. Sarah verifies the documents and shares her notes. Morgan records the review. The server blocks quote, decline and broker actions on these files. A review completion records no coverage decision. Copilot can consult the extracted passages and review notes.

Originals, extracts, notes and chat history can persist in PostgreSQL across workspace resets. Studio may retain execution data. The reviewer switcher is for simulation. Before accepting real customer material the operator needs authenticated users with enforced roles, isolated document processing and malware screening, access and retention controls for both systems, and operational validation of each supported class of business.

## Local CLI exercises

The original CLI uses a separate workspace. Keep the browser desk and CLI exercises independent. Run `./scripts/db start` first if needed.

### Read the source packet

In a separate terminal, with the database running, use the following commands.

```sh
.venv/bin/python -m src.demo seed
.venv/bin/python -m src.demo inspect --ref RWB-841
.venv/bin/python -m src.demo assess --ref ME-115
.venv/bin/python -m src.demo reader --ref RWB-841
.venv/bin/python -m src.demo checks --ref RWB-841
TARNFIELD_OFFLINE=1 .venv/bin/python -m unittest discover -v
```

The `demo-v4` workspace preserves initial cases in receipt order. Use a fresh workspace for each alternative history. Replaying an identical message returns the same revision. The CLI assumes that an operator has matched the selected case, sender and parent email. The original messages and their attachments live in `samples-v4/`. Loose copies are for inspection. The original V3 set in `samples/` remains available for comparison. Keep V2 and V3 workspaces for historical inspection.

| Command | What it shows |
|---|---|
| inspect | Original indexed messages up to a revision, including competing evidence |
| snapshot | Current messages, assignment, guide, event sequence, manual reviews and simulated deliveries |
| assess | Candidate schedules, dated reports, applicable issues and checks awaiting human verification |
| reader | A source manifest prepared for the first Studio agent, without answers or grants |

```sh
.venv/bin/python -m src.demo seed --workspace v4-a
.venv/bin/python -m src.demo partial --workspace v4-a
.venv/bin/python -m src.demo complete --workspace v4-a
.venv/bin/python -m src.demo inspect --workspace v4-a --revision 2
.venv/bin/python -m src.demo refresh --workspace v4-a
.venv/bin/python -m src.demo installer --workspace v4-a
.venv/bin/python -m src.demo seed --workspace v4-b
.venv/bin/python -m src.demo alternative --workspace v4-b
.venv/bin/python -m src.demo seed --workspace v4-c
.venv/bin/python -m src.demo unclear --workspace v4-c
.venv/bin/python -m src.demo resend --workspace v4-c
.venv/bin/python -m src.demo snapshot --workspace v4-c --ref ME-112
```

Regenerate the synthetic packets with `.venv/bin/python scripts/generate.py` and the field guide with `.venv/bin/python scripts/guide.py`. The development cluster runs under .local/ with a private Unix socket. The concurrency test leaves a uniquely named simulation workspace. Keep the cluster private.

### Exercise a human action

For a local exercise, seed a new workspace. Copy the exact `snapshot` array from `work` into a JSON action sent on stdin. Use the returned state for the next step. The command allow-list excludes agent callbacks. Only an internally verified execution can supply a recommendation. When advice is unavailable, a manual reason is required.

```sh
.venv/bin/python -m src.demo seed --workspace practice
.venv/bin/python -m src.demo work --workspace practice --ref RWB-841
# Supply a JSON body on stdin to ask about both questions
.venv/bin/python -m src.demo action --workspace practice --ref RWB-841 --actor sarah
# After a recorded decision, replace 123 with its sequence
.venv/bin/python -m src.demo audit --workspace practice --ref RWB-841 --sequence 123 --actor alex
```

Example body with the snapshot placeholder to replace

```json
{"command":"ask","snapshot":[],"topics":["schedule","installer"],"operation":"elmstead-initial"}
```

The action examples are local operator tools. The UI uses the same [permissions and review gates](architecture.md#human-decision-workflow). The local demo roster simulates identities. A public service for real risks would need authenticated staff and server-enforced delegation.

### Optional paid test

With credentials and all four workflows configured, `.venv/bin/python -m src.demo trial --ref RWB-841` starts live analysis of a seeded CLI case. It can consume credits across preparation, evidence review, correction and recheck. The [offline suite](testing.md) requires no such calls.
