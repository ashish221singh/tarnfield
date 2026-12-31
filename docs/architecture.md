# How Tarnfield prepares a decision

[Product overview](../README.md) · [Case walkthrough](../ASSESSMENT.md) · [Verification](testing.md) · [Deployment](../DEPLOYMENT.md)

A submission is a changing record. A schedule can arrive after the application, a broker can correct an earlier answer, and an underwriter can refer the file before every question is resolved. Tarnfield keeps the record in PostgreSQL. Each agent gets a bounded view of that record for one task.

![Two entry points, four SuperFlows and the human decision boundary](assets/architecture.svg)

## What runs where

| Boundary | Responsible for | Implementation |
| --- | --- | --- |
| Browser | Queue, assigned tasks, evidence viewer, conversation, simulation guide and human forms | [Workspace](../web/DESIGN.md), [thread](../web/thread.js), [case view](../web/case-work.js) |
| Web process | Scope requests to the browser workspace, handle human actions, queue live jobs and serve saved records | [Flask app](../src/app.py), [host](../src/host.py) |
| Worker | Prepare a case snapshot, check the configured Studio graph, run eligible jobs and validate returned execution data | [Worker](../src/worker.py), [jobs](../src/jobs.py), [Studio adapter](../src/studio.py) |
| PostgreSQL | Persist original files, source revisions, jobs, case events, conversations, decisions and inspections | [Store](../src/store.py), [workflow](../src/workflow.py) |
| Agent Studio | Interpret a supplied packet, propose a brief, answer a question or critique a statement | [Agent contracts](../agents/) |

The public assessment runs the web process and worker in a single container. The worker holds the Studio key. The web process holds the session secret. They share infrastructure and the database. The simulated identity switcher is suitable for fictional cases only.

## Follow a broker reply

Suppose the broker sends a corrected schedule while an installation question is still open. The desk saves the inbound email first. If analysis fails, Sarah can still inspect the attachment. The original evidence and decision history stay available.

```mermaid
sequenceDiagram
    actor S as Sarah
    participant A as Tarnfield
    participant D as PostgreSQL
    participant L as Lyzr Studio
    actor U as Morgan
    S->>A: Match the simulated reply
    A->>D: Save the next revision and its sources
    D-->>A: Current case, guide and event sequence
    opt Live analysis is available
        A->>L: Evidence packet and separate rule checks
        L-->>A: Reader result and, if eligible, proposed tasks
        A->>A: Replay validation and check revision
        opt Eligible advice
            A->>L: Check each statement against its citations
            L-->>A: Verdicts and reasons
        end
    end
    A-->>S: Show checked findings or a manual review task
    S->>A: Verify the schedule and record why
    A->>D: Keep the installer question open
    S->>A: Share the evidence checked so far
    A-->>U: Show reviewed facts and remaining gaps
```

The sequence shows the business steps. The hosted server queues the work, the browser polls for progress and the worker handles the Studio calls. A reviewer can share a partial review. The server still checks the prerequisites for each later decision.

### From original files to a brief

1. **Index the evidence.** [Email parsing](../src/evidence.py), [document parsing](../src/packet.py) and the [upload path](../src/uploads.py) produce versioned sources. [The manifest](../src/reader.py) gives each email, page and spreadsheet row an ID. For example, `r2-a1-p1` is page one of the first attachment in revision two. Unreadable material stays visible.
2. **Keep facts and rules separate.** [Tarnfield](../src/checks.py) prepares the evidence packet for the Reader. The [rule engine](../src/rules.py) calculates schedule values, checks history and evaluates authority using the guide tied to that case. The Reader has no authority grant or expected outcome. A building count alone cannot establish the number of distinct sites.
3. **Run the intake SuperFlow.** The [Submission Reader](../agents/reader.md) returns structured observations. [Evidence validation](../agents/check.js) checks source coverage, row identity, claim labels and amounts. A missing report can be a valid finding. A fabricated claim balance stops preparation. The [Preparer](../agents/preparer.md) sees the checked packet, observations, outstanding questions and permitted suggestions. [Recommendation validation](../agents/recommendation.js) checks roles, references, scope, exceptions and draft restrictions.
4. **Check the execution.** The application verifies the graph path and reruns the JavaScript checks with Node against its original inputs. The snapshot includes workspace, case, guide, revision and event sequence. [Recording the result](../src/workflow.py) checks the case again under a lock after independent review. A change during execution can invalidate the result.

The [sample library](../src/scenarios.py) supplies fictional emails, scenario descriptions and matching reply options. Descriptions belong to the picker. The analysis path uses the message, extracted sources and case record. A new upload can run without the catalogue. Structured extraction still depends on supported layouts and business mappings.

## Four agents and four SuperFlows

The mapping matters. Two agents collaborate on preparation, the same Preparer performs corrections, and the Evidence Reviewer checks both advice and chat.

| Studio workflow | Managed agent | Server contract |
| --- | --- | --- |
| Prepare one submission | Submission Reader, then Underwriting Preparer | [Intake graph](../src/preparer.py), [Reader schema](../agents/reader.schema.json), [Preparer schema](../agents/preparer.schema.json) |
| Ask about one submission | Underwriting Copilot | [Context, graph and replay](../src/copilot.py), [answer schema](../agents/copilot.schema.json) |
| Verify cited statements | Evidence Reviewer | [Verdict schema and validation](../src/reviewer.py) |
| Correct rejected findings | Underwriting Preparer | [Correction, merge and bounded recheck](../src/correction.py) |

The repository defines the managed agent configurations and Studio TEST graphs. The agents use structured output and have no delivery tools, persistent Studio memory or database write access. They share a model family. An independent pass can still repeat a mistake. Studio may retain execution data.

### When a finding fails

A correct document ID does not establish that the document supports the claim. For instance, a carrier email about claims history cannot tell us who contracts with an installer.

```mermaid
flowchart TD
    A["Reviewer checks cited statements"] --> B{"Supported?"}
    B -->|All supported| C["Show checked advice to staff"]
    B -->|Disputed advice| D["Preparer revises only disputed items"]
    D --> E{"Valid merge?"}
    E -->|Recheck changed items| F{"Recheck passes?"}
    F -->|Supported| C
    B -->|Unsafe or incomplete| G["Withhold full advice for human review"]
    E -->|No| G
    F -->|Unresolved| G
    classDef studio fill:#fff3eb,stroke:#cf6941,color:#682a10
    classDef staff fill:#e7f4ee,stroke:#32735a,color:#153e32
    class B,D,F studio
    class C,G staff
```

On an eligible rejection the reviewer identifies the disputed clause and explains the gap. The correction pass receives the original evidence and checks with the rejected targets. Tarnfield preserves accepted findings, task identity, owner and scope. It revalidates the merged brief, then requests one recheck of changed items, including a question affected by revised clarification evidence. Transport failures and unsafe output do not start a correction loop.

In limited cases, supported routine findings can remain visible as read-only context. The application withholds the full recommendation and requires a manual reason for a decision. A failed question or contradictory initial verdict prevents partial display. [Correction tests](../tests/test_correction.py) cover the merge and stopping rules.

### How Copilot knows whose turn it is

When a reviewer sends a question, [the server](../src/copilot.py) rebuilds context from the current assignment, guide, sources, outstanding questions, decisions, inspection status and saved conversation. It selects up to eight recent exchanges and up to three relevant older exchanges for that reviewer and case. Prior states are historical context. Only checked answers can supply previous answer text.

| Recorded event | What the answer should reflect |
| --- | --- |
| Sarah sent a request | She is waiting on the requested item. Sending a question does not resolve it. |
| A report arrives | Sarah needs to compare the reply with the original request and verify each answer. |
| Sarah shares a review | Morgan has a review task. A handoff does not establish that an underwriting decision occurred. |
| Alex inspects a decision | That inspection is complete. Other decisions can still need inspection. |

The Copilot selects source passages. [Citation checks](../agents/copilot.js) resolve the references, check numerical and selected factual claims, and screen action language. The application repeats those checks and sends eligible answers to the Evidence Reviewer. A rejected answer can show checked source excerpts instead of unverified model prose. Chat never enters the submission correction loop. Before saving, the application checks the case and last conversation turn again.

## Underwriting assumptions

The client supplied the history requirement, quote bands, quarterly guide cadence and referral requirement. The assessment uses a fictional policy to make those constraints executable. These choices require client validation before operational use.

**Fictional policy.** [Guide](../config/Tarnfield-guide-v4.pdf) and [machine-readable configuration](../config/guide-v4.json) use the same clause text. A1, A2 and C1 reflect client constraints. The following implementation choices need client validation.

- S1 and S2 define a narrow Ohio and Indiana program for office furniture and restaurant equipment distributors. P1 and P2 cover building use, construction and sprinklers. G1 and G2 cover installation contracts and three GL limits. These assumptions demonstrate exceptions on both lines. They have no real-world underwriting authority.
- R1 permits a named senior or CUO to receive an escalation, with CUO review for amounts over $50M or senior escalation. A partial amount cannot establish senior clearance. TIV applies to property and combined packages. Independent GL uses its own limits. B1 requires both broker intent and carrier permission for independent lines. A human must approve any formal referral. A specialist opinion cannot waive an exception. See the narrow decline delegation in the permissions table below. Authority to waive the guide or issue a CUO quote remains unspecified and blocked.
- D1 uses closed calendar intervals through the reporting end date, including adjacent segments. Issue age is measured on receipt of that report, with day 90 included. A recently issued report ending more than 90 days before receipt also needs review. This extra freshness check is a demo assumption. Each known layout states a common period for both lines. Review exceptions such as different carriers, line-specific date ranges or multiple active reports manually. An explicit no-loss statement applies only to its stated line and period.
- D2 sums exact USD building and contents values once per building. Stock is included in contents. All addresses, building IDs and the applicable revision need verification. The case may have multiple buildings at a single site. A verified subtotal is a lower bound. A newly received attachment alone cannot replace an existing schedule.
- V1 uses the latest inbound date as the exercise clock unless a reviewer supplies a date. New cases use the guide effective on receipt in Eastern time. Q4 2026 uses v4. [Q1 2027](../config/Tarnfield-guide-v5.pdf) uses [v5](../config/guide-v5.json), a fictional renewal with unchanged terms. The shared evaluator refuses a renewal with different provisions. Existing cases keep their original version. Uncovered uploads are restricted to source review. The policy system rejects edits under an existing guide ID. A review outside the effective window is blocked. A future quarter needs a new approved release and explicit reassessment of open work. No automatic policy import or migration is implemented.
- The synthetic calendar starts on 14 December 2026 Eastern. Message time stands in for receipt time. Proposed measurement uses the first substantive answer to the broker's actual request. Track requests for missing information, acknowledgements and internal referrals separately. Actual handling time, business hours and same-day results remain unmeasured. The cases are deliberate stress tests and do not estimate the portfolio mix.

## Review boundaries

`src/packet.py` parses two known PDF layouts and a bounded single-sheet XLSX format. A damaged file and a scanned continuation deliberately need manual recovery. Unsupported mappings can raise a review error. There is no OCR. Preserve unknown values and conflicting email assertions. Keep suspected replacements separate pending human selection. `Store.review_document` records the person, coverage, finding, source and reason. A replacement must be a newer readable report covering that line. The reviewer must independently verify the applicant and relevance.

`Store.assess` leaves semantic facts and authority unverified by default. Local tests supply illustrative human readings of business activity, installer, coverage scope, building uses, inventory and claims. These test labels never go into model input. A review is valid only for the workspace, case, guide, revision and event sequence from the current snapshot. `Store.screen` checks the assigned actor and named recipient against the roster. A passing screen only indicates prerequisites. Use the workflow commands below for a decision. A quote decision authorises preparation of terms. Pricing, binding and issuance remain with the policy system.

Six fictional profiles represent functions. Sarah handles intake, Morgan owns the initial broker response, Riley is the senior, Jamie represents the CUO, Devon advises on GL and Alex reviews history. The local delivery adapter records simulated clarifications, indications and administrative policy notes. Each operation ID identifies one payload. It never contacts a broker or a live policy system.

## Human decision workflow

[Workflow implementation](../src/workflow.py) · [Decision tests](../tests/test_workflow.py)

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
