# Tarnfield · Underwriting desk

An underwriting assessment for a fictional US commercial insurer. Twelve synthetic property and general liability submissions arrive as broker emails. The application indexes their evidence, checks the proposed guide and prepares a read-only input for Lyzr Agent Studio. The intake SuperFlow connects two managed agents and two validation stages. A separate SuperFlow runs the Underwriting Copilot on demand. A third SuperFlow checks the claims in eligible recommendations and chat answers. A fourth SuperFlow revises rejected findings once before an independent recheck. The human workflow records decisions, referrals, evidence and simulated handoffs. The browser workspace opens on My work and follows the same file from intake through evidence review, decision and broker communication.

## Assessment build

[Deployment guide](DEPLOYMENT.md) · [Reviewer walkthrough](ASSESSMENT.md) · [Assumptions](#client-requirements-and-assumptions)

[Open the public underwriting desk](https://tarnfield-desk-nqwi.onrender.com/). Each browser starts with its own empty workspace. Select **Start a submission** to choose a sample or upload synthetic test documents. The demo runs Studio workflows with a shared daily allowance of 20 dispatch attempts. One submission or question may use multiple attempts. Mail, reviewers and policy records are simulated. Do not submit confidential information.

The checked-in Render template and local Compose setup default to offline rehearsal. The public deployment uses the live configuration described in the deployment guide.

## Run locally

Use Python 3.12, Node.js 22, uv and PostgreSQL 17 binaries on a Unix-like machine. Run as a regular user from this folder. Use synthetic or de-identified test material only.

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
./scripts/start
```

Open [Tarnfield](http://127.0.0.1:8741/). The first visit starts an empty private workspace. Select **Start a submission** or **Simulate submission** in the top banner. Each of the twelve examples shows the original broker request, attachments, what you’ll test and whether a simulated reply is available. Browsing samples is free.

**Run live analysis** uses Studio credits and requires the configured local key and saved SuperFlow. Follow the progress from email intake to verification. Only a completed, checked execution adds the submission. If the agent withholds a recommendation, Sarah sees a manual review task. A failed execution leaves the queue unchanged. Refreshing during a run reconnects to its progress. PostgreSQL stores pending intake jobs, with one active job per workspace and three workers per process. Startup resumes queued jobs and marks abandoned running jobs interrupted. Reconcile interrupted runs with Studio before retrying because they may have used credits. The local development server waits for the worker. The hosted build returns a job ID and the browser polls for completion.

Open the new case as Sarah. **My work** shows your tasks and waiting files. **Shared submissions** pairs each active task with its owner. Switch reviewers from the sidebar profile or guide. **Start fresh** starts a separate empty workspace after confirmation. Refreshing normally preserves cases and questions. Opening an existing case through a sample link never starts another run. Ctrl+C stops the web server. Use `./scripts/db stop` to stop the private database after testing.

### Upload your own submission

In the sample picker select **Upload your own submission**. Enter the insured name, test broker address and message, then attach one to three documents. Each file may be up to 3 MiB. Use searchable PDFs with text on every page (up to 16 pages each), or single-sheet XLSX exports with literal values. Password-protected files, formulas and scans need a clean export. Large extracts may exceed the combined text budget. Run the analysis only if you can share the message, contact information, filenames and extracted content with Lyzr. All broker delivery is simulated.

The upload path works without the sample catalogue. If the catalogue is absent the live intake desk offers uploads only. Outside the configured guide period new uploads go to source review, with coverage decisions disabled. The server builds a submission from the supplied evidence. Reviewed data uses one of two paths.

- A supported application with matching identity, mapped operations and one reconciled schedule can enter the existing human workflow. A mapped format does not establish completeness or authority.
- Other readable layouts use the same Studio workflow for a cited source review. Sarah verifies the documents and shares her notes. Morgan records the review. The server blocks quote, decline and broker actions on these files. A review completion records no coverage decision. Copilot can consult the extracted passages and review notes.

Originals, extracts, notes and chat history can persist in PostgreSQL across workspace resets. Studio may retain execution data. The reviewer switcher is for simulation. Before accepting real customer material the operator needs authenticated users with enforced roles, isolated document processing and malware screening, access and retention controls for both systems, and operational validation of each supported class of business.

### Conversation workspace

Choose [Elmstead](http://127.0.0.1:8741/?file=RWB-841), run the sample once and open it as Sarah. Read the initial findings and ask **Tarnfield Agent** “Why is Canton missing?” The agent checks the schedule and application. Select a source to inspect it alongside the answer. Open **Case details & history** for sources, broker mail and history. Suggested questions follow the current answer. Select **Draft reply to Lee** to preview the request. Expand **Edit questions** to adjust it before sending to the simulated inbox. Choose **Share available facts** during a clarification to prepare a partial review. After a reply, ask “What changed?”

Tarnfield is the company. **Tarnfield Agent** is the single assistant. Type into the same box for calculations, evidence, guidance and drafts. On a live desk, every message goes to the read-only Copilot workflow, including suggested questions, follow-ups and draft requests. The [question router](web/agent.js) selects supporting views and human actions. Only the application can prepare a permitted draft or display a decision control. A reviewer must still act.

For a short tour of the [workspace design](web/DESIGN.md), open [Summit](http://127.0.0.1:8741/?file=NCP-207). Ask how the total was calculated, what the claims history shows and who can quote. The displays explain the building and contents split, the age of the report and the provisional authority level. Open the linked schedule to compare individual sites.

### Agent configuration for the server operator

Opening or refreshing a file uses saved evidence and any previous analysis. Only a sent question triggers chat inference. Live questions send synthetic file evidence, the prompt and recent context to Studio and can consume credits. Configure this on the private server before running `./scripts/start`. Use only synthetic data.

- `TARNFIELD_LIVE_QUESTIONS=1` enables all chat messages with a configured key. The private marker `.local/live-questions` keeps this choice across restarts. Set `TARNFIELD_LIVE_QUESTIONS=0` to override it for offline tests. Each profile has separate history, including read-only Compliance. A stopped request can still complete at the provider.
- With Studio credentials configured, the live desk automatically analyses each eligible new broker reply after saving it. This uses Studio credits. Refreshing a case does not trigger inference. Set `TARNFIELD_LIVE_REPLIES=0` to disable it. Rehearsal stays offline. If the agent is busy, unavailable or out of credits, the reply and its documents remain available for human review. No paid retry is scheduled. Only explicit credit failures display “No credits available to run the agent.”

Without private configuration, both options default to off. The separate, explicit single-submission execution remains available through the CLI described below or the existing session-scoped demo request (`POST /api/files/<ref>` with `command` set to `live`, the current actor and snapshot, and `confirmed` set to true). The CLI uses a separate workspace. These are operator tools for a private, loopback-only demo.

The conversation shows the relevant assistant or underwriting recommendation, its evidence and the next permitted human action. Open **Why this matters** for reasoning and source links. File analysis includes the original request, Reader observations and any unsent question. The approved email templates and server rules still govern the draft and available actions. After the reviewer acts, earlier suggestions are labelled separately. Each new revision clears the prior analysis. A failed check leaves source review available.

### Try the handoff

The guide explains when to bring in a simulated reply or switch to the next reviewer. It opens above your sidebar profile by default. On compact screens or with the sidebar collapsed, **Guide** shows the next step below the workspace. Select it for details. **Show me where** highlights the relevant submission, action or form field. The mailbox and policy system are simulated. No real email leaves the workspace. Complete each human task inside the conversation. While a form is open you can inspect a source or ask another question, then use the return link above the composer to continue your draft.

1. As Sarah, open Elmstead. Compare the five requested locations with the four on the spreadsheet. Open **Case details & history → Sources → File analysis** to inspect the saved analysis. In **values.xlsx**, expand an address to inspect the individual buildings and source rows.
2. Review the draft. **Send reply** records both questions in the local stand-in. Use **Simulate reply** in the separate guide to bring in a replacement schedule. Check Canton, enter a reason and verify the schedule. The installer question remains open. Simulate the second reply and verify the customer's direct contract separately.
3. Choose **Review evidence**, then inspect the six buildings at five sites and the current loss report. Check each item you verified, record a note and continue as Morgan. The $24.5M total exceeds Morgan's authority.
4. Refer to Riley and give a reason. Morgan can separately respond to the broker's interest request. As Riley, accept and review before making a decision. Return to Morgan to send the decision notice. In History, open either decision or switch to Alex to inspect the downloadable record.
5. Try Cedar at the $10M boundary, Farrow for a readable replacement and senior decline, Harbor above $50M, Summit for separate handling, or Brookfield for a corrected installer arrangement. A quote notice leaves any actual priced terms outstanding in the policy system.

### Questions and correspondence

- **Document checks** search current evidence, guide clauses and recorded findings using local topic matching and text search. Try “Why is Canton missing?” or “Who can quote this file?” Check the source links. The lookup also works inside evidence and decision forms without discarding the draft. Press Enter to send or Shift+Enter to add a line.
- **Interpretation** uses the separate Copilot SuperFlow when enabled. Try “What are the implications of the missing warehouse?” after asking for the insured value. Inspect the evidence links and exact excerpts. The agent can answer while you keep a review form open.
- **History** shows the latest events first. Select a message to read it in context or inspect a decision and its evidence. Old internal discussions are retained in the audit record.
- **Mail** groups incoming messages and sent replies by revision. Expand a sender to open the message and its attachments. Sarah chooses approved clarification topics and previews the message. Morgan separately handles the substantive reply. All messages stay inside the local simulation.
- The submission brief shows the current reviewer’s actions. Intake and underwriting can overlap. A partial review can go to Morgan while Sarah waits for missing information. The review form records what the reviewer checked. The authority rules control which decisions are available.

### What the demo uses

Flask and Waitress serve an HTML, CSS and JavaScript client and reuse the Python evidence and authority checks directly. PostgreSQL stores original attachments, revisions, decisions and simulated deliveries. Node runs the same validation scripts used inside SuperFlow. All browser assets are local. The five switchable staff profiles illustrate different powers in a controlled demo. Profile selection is not authentication. Keep this development server on loopback. The hosted build uses a TLS proxy and defaults to invitation-only access unless explicitly set to public.

The sample inbox reads 12 fictional submissions in `samples-v5/` and supports 11 scripted replies across eight files. Some questions intentionally stay open. Run `python -m scripts.portfolio` to rebuild the exhibits. Only the simulator uses the scenario descriptions and reply catalog. The app derives initial suggestions from the messages and supported PDF and schedule layouts. The older CLI exercise and offline replay use the original v4 evidence. Existing cases keep the evidence they were opened with. The broker and policy adapters record local deliveries only. There is no external mailbox, arbitrary upload, policy issuance or automatic follow-up. The user reviews every attestation and message. A decision requires a human reason.

**Offline rehearsal** runs with `./scripts/rehearse` on [port 8742](http://127.0.0.1:8742/). It uses a separate session cookie, preloads twelve v4 cases and revalidates the [recorded Elmstead run](config/elmstead-recording.json) against the exact original inputs. Chat searches the file locally. Studio access and recovery of live intake jobs are disabled. See the [assessment walkthrough and test plan](ASSESSMENT.md).

### Optional CLI checks

In a separate terminal, with the database running, use the following commands.

```sh
.venv/bin/python -m src.demo seed
.venv/bin/python -m src.demo inspect --ref RWB-841
.venv/bin/python -m src.demo assess --ref ME-115
.venv/bin/python -m src.demo reader --ref RWB-841
.venv/bin/python -m src.demo checks --ref RWB-841
.venv/bin/python -m unittest discover -v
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
./scripts/db stop
```

Regenerate the synthetic packets with `.venv/bin/python scripts/generate.py` and the field guide with `.venv/bin/python scripts/guide.py`. The development cluster runs under .local/ with a private Unix socket. The concurrency test leaves a uniquely named simulation workspace. Keep the cluster private.

## Client requirements and assumptions

**Confirmed in discovery.** The team works oldest first. A submission consumes about 45 minutes of assistant effort. Roughly four in ten arrive with missing information. The client wants a same-day first response on complete submissions. A person makes every decision to quote, decline or refer. The requested history covers five years and must have been issued within 90 days. Quote authority goes through $10M total insured value for underwriters and $50M for senior underwriters. Larger risks go to the Chief Underwriting Officer (CUO). All exceptions and listed triggers require referral. The real guide is a quarterly 22-page PDF. The exercise explicitly asks us to create the specific rules.

**Fictional policy.** [Guide](config/Tarnfield-guide-v4.pdf) and [machine-readable configuration](config/guide-v4.json) use the same clause text. A1, A2 and C1 reflect client constraints. The following implementation choices need client validation.

- S1 and S2 define a narrow Ohio and Indiana program for office furniture and restaurant equipment distributors. P1 and P2 cover building use, construction and sprinklers. G1 and G2 cover installation contracts and three GL limits. These assumptions demonstrate exceptions on both lines. They have no real-world underwriting authority.
- R1 permits a named senior or CUO to receive an escalation, with CUO review for amounts over $50M or senior escalation. A partial amount cannot establish senior clearance. TIV applies to property and combined packages. Independent GL uses its own limits. B1 requires both broker intent and carrier permission for independent lines. A human must approve any formal referral. A specialist opinion cannot waive an exception. The fictional decline delegation below is the sole demo exception. Authority to waive the guide or issue a CUO quote remains unspecified and blocked.
- D1 uses closed calendar intervals through the reporting end date, including adjacent segments. Issue age is measured on receipt of that report, with day 90 included. A recently issued report ending more than 90 days before receipt also needs review. This extra freshness check is a demo assumption. Each known layout states a common period for both lines. Review exceptions such as different carriers, line-specific date ranges or multiple active reports manually. An explicit no-loss statement applies only to its stated line and period.
- D2 sums exact USD building and contents values once per building. Stock is included in contents. All addresses, building IDs and the applicable revision need verification. The case may have multiple buildings at a single site. A verified subtotal is a lower bound. A newly received attachment alone cannot replace an existing schedule.
- V1 uses the latest inbound date as the exercise clock unless a reviewer supplies a date. New cases use the guide effective on receipt in Eastern time. Q4 2026 uses v4. [Q1 2027](config/Tarnfield-guide-v5.pdf) uses [v5](config/guide-v5.json), a fictional renewal with unchanged terms. The shared evaluator refuses a renewal with different provisions. Existing cases keep their original version. Uncovered uploads are restricted to source review. The policy system rejects edits under an existing guide ID. A review outside the effective window is blocked. A future quarter needs a new approved release and explicit reassessment of open work. No automatic policy import or migration is implemented.
- The synthetic calendar starts on 14 December 2026 Eastern. Message time stands in for receipt time. Proposed measurement uses the first substantive answer to the broker's actual request. Track requests for missing information, acknowledgements and internal referrals separately. Actual handling time, business hours and same-day results remain unmeasured. The cases are deliberate stress tests and do not estimate the portfolio mix.

## Review boundaries

`src/packet.py` parses two known PDF layouts and a bounded single-sheet XLSX format. A damaged file and a scanned continuation deliberately need manual recovery. Unsupported mappings can raise a review error. There is no OCR. Preserve unknown values and conflicting email assertions. Keep suspected replacements separate pending human selection. `Store.review_document` records the person, coverage, finding, source and reason. A replacement must be a newer readable report covering that line. The reviewer must independently verify the applicant and relevance.

`Store.assess` leaves semantic facts and authority unverified by default. Local tests supply illustrative human readings of business activity, installer, coverage scope, building uses, inventory and claims. These test labels never go into model input. A review is valid only for the workspace, case, guide, revision and event sequence from the current snapshot. `Store.screen` checks the assigned actor and named recipient against the roster. A passing screen only indicates prerequisites. Use the workflow commands below for a decision. A quote decision authorises preparation of terms. Pricing, binding and issuance remain with the policy system.

Six fictional profiles represent functions. Sarah handles intake, Morgan owns the initial broker response, Riley is the senior, Jamie represents the CUO, Devon advises on GL and Alex reviews history. The local delivery adapter records simulated clarifications, indications and administrative policy notes. Each operation ID identifies one payload. It never contacts a broker or a live policy system.

## Human decision workflow

[Workflow implementation](src/workflow.py) · [Decision tests](tests/test_workflow.py)

The CLI uses a local demo roster. Staff IDs simulate an authenticated identity. A public client must never choose a privileged actor or submit a trusted review directly. All messages and policy entries stay in the local database.

| Action | Responsible person | Conditions and evidence |
|---|---|---|
| Ask and resolve | Sarah sends. An assigned reviewer verifies each answer. | Choose supported question topics. The server supplies the original recipient and wording. A reply alone does not clear a topic. Verification requires a later readable source and a reason. |
| Review or correct | Sarah or an assigned underwriter | Submit the current facts, source IDs and reason. Replacing the fact set preserves earlier readings. Totals derive from the selected schedule. A different dollar figure requires corrected evidence. |
| Approve separate handling | Morgan | Cite the broker’s exact request and record the carrier permission. Staff attest to its meaning. Keep a package together by default. |
| Refer | Assigned underwriter | Confirm identity and scope, specify why and name a qualified recipient. Open evidence questions can remain. Morgan retains the broker response. The recipient acknowledges the handoff before acting. |
| Quote | Assigned underwriter or senior | Recheck the current guide, selected evidence, relevant open questions and authority in the transaction. A mandatory referral always blocks a quote. |
| Decline | Assigned senior after acceptance | Fictional addendum demo-r1-01 allows a decline only for a previously referred and still confirmed G1 or G2 exception on GL or a package. The remaining review and amount checks must pass. This needs client validation. |
| Respond | Morgan | An interest request may receive a non-binding indication. A quote or decline notice must link to a recorded decision. A request for terms stays outstanding after a quote notice. |
| Audit | Alex or underwriting reviewer | Retrieve the specific event, evidence through its revision, prior corrections, guide, recommendation or manual reason, rationale and policy entry. Alex can finish each inspection once. The completion appears in the conversation and clears the task after all decisions are inspected. It leaves underwriting events and authority unchanged. |

The database serialises writes for each case. Each command supplies the snapshot shown to the operator. A stale review or competing write requires a refresh. New messages reopen evidence review, preserve the earlier decisions and retain the referral recipient. Formal decisions and the local policy entry commit together. A failed local write rolls back both. A production connector would need separate durable delivery and retry tracking.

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

Run `.venv/bin/python -m unittest tests.test_workflow tests.test_preparer -v` for complete offline examples. The broker and policy adapters simulate local records. Outstanding questions use a small topic catalogue. The assistant can manually raise a distinct topic while the conservative SuperFlow guard still withholds additional AI-drafted questions after prior outreach. The raw broker message interface is disabled.

## Studio handoff and limitations

**Tarnfield | Prepare one submission** is a saved ten-node development draft. The graph is generated by [src/preparer.py](src/preparer.py) using the Reader and evidence nodes from [src/studio.py](src/studio.py). The managed agents use strict structured output with no tools, memory or agent message storage enabled. Studio may retain execution data. Use synthetic inputs only.

```text
Tarnfield  →  snapshot and V4 checks
SuperFlow  →  Submission → Read evidence → Check evidence → Can prepare brief?
                  no    → Review required
                  yes   → Prepare brief → Check recommendations → Ready for human review?
                               no  → Withhold recommendations
                               yes → Human review
Tarnfield  →  verify both branches, replay checks and recheck the current snapshot
```

1. The case’s pinned [v4](config/guide-v4.json) or [v5](config/guide-v5.json) is the rule source. [rules.py](src/rules.py), [packet.py](src/packet.py) and [Store.assess](src/store.py) apply it to the documents and any current trusted review. [checks.py](src/checks.py) packages rule text, findings, candidate schedules, history, claims and authority from the same locked snapshot into a separate trigger field. A subtotal can signal a possible escalation. It cannot establish quote authority.
2. The Submission Reader (gpt-5.4) receives only the document packet. [check.js](agents/check.js) checks the manifest, row identity, construction, sprinkler protection, labelled values, claim status, coverage and paid, outstanding and incurred amounts inside SuperFlow. It supplies the Preparer with the source IDs available for each issue. Missing business information can still support a clarification. Invalid evidence stops processing.
3. The Underwriting Preparer (gpt-5.4) receives the evidence, unverified Reader observations, checks and allowed actions together in `brief_input`. It identifies the original request, separates assistant and underwriter tasks and may draft one unsent question. It has no database or delivery access.
4. [recommendation.js](agents/recommendation.js) validates structure, roles, scope, the quoted request, evidence and issue IDs, mandatory referral coverage and clarification restrictions. It derives rule references and attaches the complete original checks. Each clarification topic has its own record of the request, any matching reply and the human verification. An open or previously asked topic cannot be drafted again by the agent. Unrelated gaps can still be raised. A reply alone never closes a question. The gate also checks issue-to-source links and selected contradictions in the proposed text. It does not prove the meaning of arbitrary text or guarantee that a cited source supports the interpretation. The application verifies both branches and replays both checks before accepting a current result. On malformed data, service errors or timeout, withhold advice. The terminal nodes are signals only. No decision, email or assignment is executed.
5. The offline `checks` command needs no key. With a matching draft and credential, run `.venv/bin/python -m src.demo trial --ref RWB-841` to make a paid test run through the [execution API](https://docs.lyzr.ai/enterprise/api/superflow/executions/execute). It prints readiness for human review and a reason. For a fresh workspace, explicitly run `.venv/bin/python -c 'from src.preparer import install; install(create=True)'`. This creates the missing agents and upgrades a matching draft. It refuses unexpected configurations. Tests use local controlled outputs and require no Studio access.

### Evidence Reviewer

The [review adapter](src/reviewer.py) checks eligible findings, draft questions and supported chat answers through the **Tarnfield | Verify cited statements** TEST draft. The [reviewer](agents/reviewer.md) has no delivery tools. For a rejection it must identify an exact clause, explain the evidence gap or conflict and cite an available source when applicable. The application validates the execution, input, target coverage, clause and source IDs. Missing or unsafe reviews withhold the handoff.

For unsupported or contradictory submission advice, [one correction pass](src/correction.py) sends only the rejected items and feedback to **Tarnfield | Correct rejected findings**, with the original evidence and checks. It uses the [same Preparer](agents/preparer.md). The application preserves approved items, task identity, scope and owner. It validates the full merged brief and asks the independent reviewer to check the changed items once, including a question affected by revised clarification evidence. These two additional calls consume credits. The reviewer shares a model family with the generating agents and can make similar mistakes. Chat answers never enter this repair loop.

Failed corrections stay with the human reviewer. When the original rejection affected only routine verification items, a separately validated subset can appear as read-only findings with the outstanding checks. The app withholds the full handoff and requires a manual reason for a decision. A failed question, unsafe suggestion or contradiction in the initial review precludes partial display. The decision record preserves review status and available feedback.

Check saved configuration without inference using `.venv/bin/python -c 'from src import reviewer, correction; reviewer.provision(); correction.provision()'`. For a new authorized Studio workspace, provision the Preparer first and use `provision(create=True)` for missing reviewer and correction resources. Provision all four workflows before live use.

**Verification scope.** Four agents and four TEST drafts were read back. A live intake produced three supported findings out of four and a supported question. A separate live test corrected that one rejection and passed its independent recheck. The historical verdict lacked a clause explanation, so the test supplied a neutral instruction to check the premises. The other three findings and broker question stayed identical. The full new loop from fresh intake through correction has been exercised with simulated transport only. Previously saved cases retain their original results.

**Operating boundaries.** The simulator owns its sample descriptions and scripted replies. The business checks receive the evidence and workflow record. A free-form email subject must include a matching application name and reference for the alternate routing path. Supported spreadsheets can reorder headers or use defined aliases. Unknown mappings, ambiguous units, ambiguous claim lines and conflicting identity evidence require manual handling. Studio agents can suggest steps. The application controls assignments, version checks, delivery and decisions. New live results record a digest of the local contracts and workflow definitions used for verification. This digest is not an attestation from the model provider.

This local scaffold trusts operator input. Before use with real records it needs authentication, restricted database roles and tenant isolation, secure upload and parsing controls, staff delegation and exception approvals, operational supervision of the local job queue, reconciliation, tested backups, retention and independent audit logging. Append-only triggers do not protect against a database administrator.

## Underwriting Copilot

The separate **Tarnfield | Ask about one submission** draft calls **Tarnfield | Underwriting Copilot** (gpt-5.4). Use `.venv/bin/python -c 'from src.copilot import provision; provision()'` to check an existing draft without inference. With an authorised new Studio workspace, `provision(create=True)` creates missing resources. It refuses mismatched drafts. The [graph and adapter](src/copilot.py), [instructions](agents/copilot.md), [schema](agents/copilot.schema.json) and [citation check](agents/copilot.js) are versioned together.

The server assembles synthetic evidence, guide clauses, current checks, review milestones, any current findings and recent supported exchanges from one reviewer on one file. Studio memory and tools are off. The app divides each source into lossless passages with request-local identifiers. Copilot selects an identifier within a source. The Code node resolves the original passage, checks references, numeric support, selected negations, claim status, amount labels and action language, and suppresses unsupported answers. The app repeats these checks with its original request. The server checks which branch executed. These checks cannot prove that a conclusion follows from an excerpt. Humans must inspect the sources. A blocked answer displays no model text. A changed file invalidates an in-flight answer.

Each live question includes the current reviewer’s task, location in the queue, next step, prior analyses, review evidence, correspondence, referrals and decisions on that case. The server keeps the full case history. The model receives up to eight recent exchanges and up to three relevant older ones retrieved by topic overlap, cited titles, identifiers, an explicit revision or a request for the first exchange. A report superseded by later case activity is available as history and no longer supplies current recommendations. The same reviewer, case, workspace and guide boundaries apply across revisions. Only checked answers are included and older states are marked. Conversation is context only. Only turns for the current state can show actions. Earlier saved questions, checked answers and workflow events are displayed in a dated, read-only thread. The browser tab also preserves local lookup text and the wording of previous on-screen briefs in session storage. These display copies never become evidence. Approval, delivery and other changes require human confirmation in a permitted form. The local demo lacks production authentication, retention controls and spending limits.

A live question from Sarah on the original Elmstead file passed the six-node Copilot workflow on its five-node supported branch. The cited email opened and the answer survived a reload without a delivery or underwriting event. The answer confirmed all five warehouses. The broker’s wording only said “both lines”, so it left the coverage names unresolved. Tests with a simulated Studio transport cover follow-ups, invalid citations, the withholding branch and automatic reassessment on updated broker evidence. These checks do not establish accuracy on other live files.

## Local Studio access

Use `./scripts/lyzr login` in an interactive terminal to enter the intended workspace API key from Agent Studio. Open the user menu at the bottom of the sidebar and choose [Settings → Credentials](https://docs.lyzr.ai/enterprise/agent-studio/superflow/triggers-and-schedules) to create or copy a Lyzr key. The [quickstart](https://docs.lyzr.ai/enterprise/get-started/quickstart) also calls this Account → API Keys. This project helper checks read access to the Lyzr agent list. After a successful check it stores the key in plaintext in `.local/lyzr.key` with owner-only permissions. This directory is excluded from Git, Docker and Vercel. Never share or archive it. To remove that local credential, delete that file. Revoke compromised keys in Studio.

Run `./scripts/lyzr status` to repeat the read-only check. An exported `LYZR_API_KEY` takes precedence for status. The helper suppresses the credential and agent details. It does not provision agents, verify write permissions or run inference.
