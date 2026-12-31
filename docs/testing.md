# Verification record

[Overview](../README.md) · [Run a case](../ASSESSMENT.md) · [Architecture](architecture.md)

Assessment snapshot, 31 December 2026. The hosted desk used synthetic evidence, simulated roles, a mock policy record and a simulated broker mailbox. The live agent calls used Lyzr Studio TEST workflows.

## Online end-to-end test

[Read the Meridian case story](../README.md#online-test-from-intake-to-inspection) · [See the saved completion screen](assets/meridian-inspected.png)

**Question under test.** Can the team follow up on incomplete loss history, reach an authorized decision and reconstruct it later when automation stops?

| Checkpoint | Evidence from the hosted session |
| --- | --- |
| Intake | [RWB-906](../samples-v5/RWB-906/broker.eml) requested both lines. The group program’s pipe loss had no confirmed amount. An unsupported recommendation was withheld. Sarah requested the claims history. |
| Broker reply | [Lee’s response](../samples-v5/RWB-906/replies/carrier.eml) added a carrier statement. Revision 2 started live analysis. A check incorrectly treated the outgoing request as claim evidence. The desk kept the attachment available for manual review. |
| Copilot | After the reply, the live answer distinguished receiving a report from verifying it. The independent reviewer supported the answer. |
| Handoff | Sarah verified five years of property and liability history. [Claim P-372](../samples-v5/RWB-906/replies/loss-history.pdf) was closed. The [schedule](../samples-v5/RWB-906/values.xlsx) listed $6.1 million in building value and $1.9 million in contents. |
| Decision | Morgan recorded why the package was within authority, acknowledged direct review of the evidence and sent the simulated response. No actual price or binder was issued. |
| Inspection | Alex inspected the revision 2 decision. The saved screen shows **To inspect 0**, **Completed 1** and **1 of 1 inspected** after a reload. |

## Checks beyond the hosted journey

| Check | Observed result | Limit of the evidence |
| --- | --- | --- |
| Offline regression | 198 tests passed on the [assessment code](https://github.com/ashish221singh/tarnfield/tree/cb1b720ae30673579bacc86e9224e8783790356d). | The suite controls agent outputs and exercises validation and workflow behavior. It cannot measure accuracy on a new portfolio. |
| Live reply and correction | Replaying the same reply exposed an outbound request treated as claim evidence, an empty spreadsheet note and a delivery check that rejected a cited receipt. After fixes, the independent reviewer supported three of four findings. The Preparer corrected only the rejected finding. The recheck supported all four. The other three were unchanged. | This used isolated executions and replayed outputs across fixes. The original case did not acquire a new verdict. A fresh, uninterrupted end-to-end run on the final build remains unverified. |
| Live Copilot | Asked what to do after the reply arrived. Copilot directed Sarah to verify each answer and keep unresolved items open. The Evidence Reviewer supported the answer. | One supported answer demonstrates the path. Follow-ups, stale context and withholding are also covered offline. |

The disputed finding concerned installer responsibility. A claims email could not resolve who hired an installer. The corrected finding limited the task to checking the stated operations against any explicit amendment. This illustrates why a valid citation alone is insufficient.

## Reproduce the offline checks

Follow the [development prerequisites](development.md#start-offline). Run from the repository root. Use a local test database. Leave it running if another local desk is using it.

```sh
./scripts/db start
TARNFIELD_OFFLINE=1 .venv/bin/python -m unittest discover
for file in web/*.js agents/*.js; do node --check "$file" || exit 1; done
```

The [offline CI workflow](../.github/workflows/offline.yml) also builds the container and checks the sample library without network access at runtime.

| Question to challenge | Where to look |
| --- | --- |
| Does a submission work without a matching sample ID? | [Uncatalogued submission](../tests/test_portfolio.py), [upload routing](../tests/test_uploads.py) |
| Can a fabricated amount, wrong claim status or unrelated receipt pass? | [Evidence checks](../tests/test_reliability.py), [recommendation checks](../tests/test_preparer.py) |
| Can an agent change an approved item during repair? | [Correction identity and one-recheck limit](../tests/test_correction.py) |
| Does an older answer override a later broker reply? | [Conversation and case isolation](../tests/test_copilot.py), [rejected advice](../tests/test_release.py) |
| Can the wrong person act, or can a later change rewrite a decision? | [Authority, snapshots and inspection](../tests/test_workflow.py), [review controls](../tests/test_review_controls.py) |

## What a pilot would need to establish

1. Agree which submissions count as complete, the business calendar and the event that constitutes a substantive response. Measure the same population before and after introduction.
2. Sample unfamiliar layouts, partial replies, contradictory evidence and referrals. Have underwriters independently label the critical facts and expected handling. Track unsupported statements, valid answers withheld and discrepancies that survive review.
3. Record handling time, broker wait, internal queue time, rework, latency and actual billed credits per case. Hosted dispatch attempts count requests to workflows. A single workflow can invoke multiple agents. Direct Studio activity falls outside the hosted counter.
4. Verify authenticated staff access, data isolation, document screening, retention, recovery, audit integrity and reconciliation with the client's policy system before accepting real customer records.
