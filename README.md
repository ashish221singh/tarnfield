# <img src="web/assets/favicon.svg" alt="" width="30" height="30"> Tarnfield Underwriting Desk

**From a broker’s email to a decision someone can explain.** Tarnfield helps assistants prepare commercial property and general liability submissions for underwriters. A person makes every decision to quote, decline or refer.

[Open the desk](https://tarnfield-desk-nqwi.onrender.com/) · [Online test](#online-test-from-intake-to-inspection) · [Walkthrough](ASSESSMENT.md) · [Agent architecture](#how-the-app-and-agents-work-together) · [Assumptions](#client-requirements-and-assumptions) · [Run offline](#run-locally-without-studio-credits)

## Why does a first response take three working days?

At Tarnfield, the fictional insurer in this assessment, nine assistants and fourteen underwriters handle **1,200 submissions a month**. The client estimates **45 minutes of assistant effort** per file. Yet a broker who has approached several insurers waits **three working days on average** to hear back.

Dana, the head of underwriting operations in the brief, could estimate hands-on effort but had no breakdown of the elapsed time. A file might be waiting for assignment, a corrected schedule or someone with higher authority. We chose to make those handoffs visible alongside the first read.

We designed the desk so anyone opening a file can answer three questions. **What can I do now? Which evidence supports it? Who goes next?**

| What we learned from underwriting operations | What changed in the product |
| --- | --- |
| The team works oldest first. | **My work** starts in receipt order. **Shared submissions** shows who owns the next action. |
| About four in ten files arrive incomplete, often missing claims history or building details. | An assistant can verify each broker answer separately and share a partial review while other questions stay open. |
| The team wants a same-day reply on complete files. | An underwriter can confirm interest if that is what the broker requested. A request for priced terms stays open after a quote notice. |
| Even a complete file may exceed someone’s authority. | The desk checks the value and guide exceptions separately. A referral names the next reviewer and preserves the original reason. |
| Compliance must explain a past decision after documents change. | Each decision keeps its evidence versions, applicable guide, advice or manual review, decision maker, rationale and time. |

## One submission, two different questions

**Elmstead asks for five warehouses. The spreadsheet has five buildings. Is anything missing?**

Yes. Two buildings share the Dayton address. The schedule covers four sites and leaves out Canton. Meanwhile, the application and broker email leave a second question about who hires the installer. Sarah, the underwriting assistant, can open the source beside either finding before drafting a reply to Lee, the broker.

[![Sarah’s desk with the two questions and the original schedule showing four sites, five buildings and $18.5 million](docs/assets/elmstead-review.png)](docs/assets/elmstead-review.png)

*Offline rehearsal with fictional documents. The desk keeps the conversation and the source side by side.*

1. **Sarah checks the reply.** The replacement schedule adds Canton. Six buildings at five sites now total **$24.5 million**, up from $18.5 million. Sarah verifies the replacement against the original. The installer question stays open until she checks the separate answer.
2. **Morgan refers the case.** The verified value exceeds the underwriter’s $10 million quote authority. Morgan records the reason for referring it to Riley, a senior underwriter, and keeps responsibility for replying to Lee.
3. **Riley decides and Alex inspects.** Riley accepts the referral and records a decision with a rationale. Morgan reviews the notice before sending it. Alex in compliance can reconstruct what each person knew when they acted.

<details>
<summary>See the revised schedule and the question that stayed open</summary>

![The Canton location adds $6 million. Sarah still needs to verify the change and the installer question remains unanswered.](docs/assets/elmstead-reply.png)

</details>

[Follow Elmstead step by step](ASSESSMENT.md) or [inspect the fictional email and attachments](samples-v5/RWB-841/).

## How the app and agents work together

The app owns the case record. Four managed agents in **Lyzr Agent Studio** interpret evidence and propose work through four SuperFlows. A new submission or eligible reply starts analysis. A reviewer’s question starts a separate read-only path. Opening a saved case reuses its record.

[![Tarnfield sends a versioned case or a reviewer question to Studio. It checks the result, requests independent evidence review and permits one correction of disputed submission advice. Staff own all decisions.](docs/assets/architecture.svg)](docs/assets/architecture.svg)

| Component | What it contributes | What checks it |
| --- | --- | --- |
| [Submission Reader](agents/reader.md) | Reads across revisions and identifies facts, gaps and conflicting statements. | [Evidence checks](agents/check.js) compare locations, claim status and amounts with the referenced rows and pages. |
| [Underwriting Preparer](agents/preparer.md) | Proposes tasks for each reviewer and may draft a broker question. | [Recommendation checks](agents/recommendation.js) enforce role, source, rule and outstanding-question constraints. |
| [Evidence Reviewer](agents/reviewer.md) | Challenges each eligible finding, draft question or chat answer against the evidence. | [Tarnfield](src/reviewer.py) checks the verdict and cited clause. Only disputed submission advice gets [one correction and recheck](src/correction.py). |
| [Underwriting Copilot](agents/copilot.md) | Answers questions from this case, the reviewer’s current assignment and relevant history. | [Citation checks](agents/copilot.js) and evidence review can withhold an answer. Chat cannot send, approve or change the case. |

For example, **“What should I do?”** has different answers before and after Lee replies. While waiting, Sarah has already sent the request. After a new report arrives, her task is to verify it. The app supplies that distinction from recorded events. A previous chat answer cannot mark the work complete.

[Explore the execution diagrams, memory and failure paths](docs/architecture.md) · [Inspect the decision controls](src/workflow.py)

## Online test from intake to inspection

**Could the team finish a file when the agent withheld its recommendation?** On 31 December 2026, we took [Meridian Distribution](samples-v5/RWB-906/) through the deployed desk using live Lyzr workflows, fictional documents and simulated staff, mail and policy records.

The broker wanted an indication for both coverages by Thursday morning. Meridian was leaving a group insurance program. Its controller remembered a burst pipe, but couldn’t say whether the insurer had paid anything. The claims report was missing.

1. **Sarah asked for the carrier record.** The file moved to Waiting. When Lee replied, the desk saved the report as revision 2 and started analysis. A validation check withheld the recommendation, so Sarah still needed to inspect the source.
2. **Copilot identified the next task.** We asked “What should I do?” It answered, “Your current action is to verify the broker’s reply against the documents.” The [carrier report](samples-v5/RWB-906/replies/loss-history.pdf) showed the pipe claim was closed with **$28,600 paid and $0 outstanding**. Sarah verified the report and handed the file to Morgan.
3. **Morgan recorded the decision.** The verified $8 million warehouse was within Morgan’s authority. Morgan documented the direct evidence review, recorded a decision to offer terms for both lines and sent the simulated notice.
4. **Alex inspected the record.** Compliance could trace the decision back to the original request, the broker’s reply, Sarah’s verification and Morgan’s rationale. After a reload, the queue still showed **1 of 1 inspected**.

[![Hosted Meridian test after reload. Alex’s queue shows zero decisions to inspect and one completed inspection.](docs/assets/meridian-inspected.png)](docs/assets/meridian-inspected.png)

**What the separate Studio replay taught us.** A claims email couldn’t establish who hired an installer. The Evidence Reviewer challenged that inference, and the Preparer revised only that finding. The recheck brought the result from **3 of 4 to 4 of 4 supported**. The hosted case kept its original manual review. [See the test evidence and limits](docs/testing.md).

## What we chose to finish

We prioritized partial replies, changed evidence and authority checks because each can change who should act next. If the agent cannot support a recommendation, the reviewer can still inspect the documents and record a manual rationale. The same authority limits apply.

The assessment uses **real Studio agents** with synthetic submissions, simulated mail and a stand-in policy record. Pricing, binding and issuance stay with the existing policy system. The [sample picker](src/scenarios.py) describes each scenario for the reviewer. The [agent input](src/reader.py) comes from the actual case evidence and history.

## Try it

- **Public desk** — Choose **Simulate submission** to browse 12 fictional cases or paste a synthetic broker email and attach one to three supported documents. Live analysis, eligible replies and chat depend on available Studio credits and shared limits. A single action can make several calls. Use only synthetic data.
- **Offline rehearsal** — Explore the workflow locally without a Studio account. The desk preloads 12 earlier cases, checks a recorded Elmstead result against its original inputs and uses local document search for chat.

### Run locally without Studio credits

With Python 3.12, Node.js 22, uv and PostgreSQL 17 binaries on your path, run these commands from the repository root as a regular user.

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
./scripts/rehearse
```

Open [Elmstead on localhost](http://127.0.0.1:8742/?file=RWB-841). Stop with Ctrl+C, then run `./scripts/db stop` when finished.

[Docker setup](DEPLOYMENT.md#rehearse-locally) · [Development and live configuration](docs/development.md) · [Tests and verification](docs/testing.md)

## Client requirements and assumptions

**Confirmed in discovery**

- The client requests five years of claims history issued within the last 90 days. There is no formal definition of a complete submission or first response.
- Underwriters may quote through $10 million in total insured value, senior underwriters through $50 million. Larger risks go to the Chief Underwriting Officer. Exceptions and mandatory guide triggers require referral regardless of value.
- The client revises its appetite guide quarterly and asked us to create the detailed rules for this exercise.

**Choices we made for the assessment**

- **Scope.** The fictional [v4 guide](config/Tarnfield-guide-v4.pdf) covers Q4 2026 and [v5](config/Tarnfield-guide-v5.pdf) covers Q1 2027. We modeled office furniture and restaurant equipment distributors in Ohio and Indiana. Unmapped readable uploads and uploads outside the guide period go to restricted source review.
- **Evidence.** Count building and contents once per building, including stock in contents. Require human verification of replacement schedules. Check report age and reporting gaps separately. A missing report cannot establish zero claims.
- **Authority.** Keep property and general liability together unless the broker and carrier allow separate handling. Our fictional senior decline permission applies only to specific referred liability exceptions. No general waiver or unlimited executive quote authority is assumed.
- **People and systems.** The role switcher demonstrates responsibilities without authenticating staff. A quote decision authorizes preparation of terms. The simulated policy entry and decision are saved together.

[Detailed rule assumptions and permissions](docs/architecture.md#underwriting-assumptions) · [Deployment boundaries](DEPLOYMENT.md)

## What we verified and what we would measure

The [verification record](docs/testing.md) covers **198 passing offline tests**, the hosted journey and live execution of all four SuperFlows across separate runs. A fresh, uninterrupted run on the final release remains unverified.

For a pilot, measure the share of **complete submissions receiving a substantive answer the same business day**. Count a request for missing information separately. Track time to pickup, broker waiting time, rework and unsupported recommendations alongside response time. The three-day average covers all arrivals, so it cannot establish the improvement for complete files. We have yet to measure that outcome.
