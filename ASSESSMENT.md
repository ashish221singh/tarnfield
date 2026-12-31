# Tarnfield assessment walkthrough

Can an assistant turn a broker email into a reviewable file, can the right person make a supported decision, and can compliance reconstruct it later?

[Open the public assessment](https://tarnfield-desk-nqwi.onrender.com/) · [Read the product rationale](README.md) · [View the architecture](docs/architecture.md) · [See verification results](docs/testing.md)

Use synthetic data only. Live analysis, replies and chat consume shared Studio credits. For a walkthrough without credits, follow the [offline setup](docs/development.md#start-offline).

## See a completed online case

[Follow Meridian from intake through inspection](README.md#online-test-from-intake-to-inspection). The case study connects the original synthetic documents, Copilot’s next step and the [saved completion screen](docs/assets/meridian-inspected.png). Reading it uses no Studio credits.

## Local alternatives

- Run `./scripts/rehearse` for the [offline rehearsal](http://127.0.0.1:8742/). It starts with twelve original sample files, local search and simulated messages. Only exact matches qualify for recorded results. A recorded run demonstrates an earlier output. It cannot establish current model performance.
- Run `./scripts/start` for the [live desk](http://127.0.0.1:8741/). A fresh session starts empty. Studio execution needs credentials and credits. Use only authorized synthetic or de-identified test material. Mail and policy operations are simulated on both desks.

**Guide currency** — The fictional v4 guide covers the 2026 samples. Its v5 successor covers the first quarter of 2027. Uploads outside the supported periods enter restricted source review. Dated samples keep their original context.

## Walk through three cases

| Case | What to do | What must be true |
| --- | --- | --- |
| [Elmstead](https://tarnfield-desk-nqwi.onrender.com/?file=RWB-841) · corrected submission | As Sarah, compare the requested sites with the schedule. Review the draft asking about the missing site and installer. Use the guide to receive each reply. Check the replacement schedule, then the installer answer. Select the corrected schedule and verify the evidence before handoff. | The first reply leaves the second question open. The schedule shows five sites and six buildings. The $24.5 million total exceeds Morgan’s authority. |
| Elmstead · decision and history | As Morgan, record a reason for referral. As Riley, accept and review the evidence before recording a decision and reason. As Morgan, review and send the simulated response. As Alex, open each decision separately. | The senior decision links to the earlier referral, source versions, broker corrections and human rationale. The earlier record contains no later decision. The decision record distinguishes agent advice from independent human review. |
| [Cedar](https://tarnfield-desk-nqwi.onrender.com/?file=NCP-215) · routine quote | As Sarah, check the building use, values and loss history. Hand off to Morgan. Review authority and record the decision. If quoting, inspect the outgoing notice and the resulting task. | Unknown use blocks verification of values. A quote notice leaves priced terms due when requested. The reviewer can see who still owes work. |
| Unfamiliar upload · live desk | Submit an unseen test business and one to three supported documents with a different layout. Ask which evidence supports the next action. Repeat with one material fact changed. | The answer cites the correct file and version or clearly identifies what cannot be verified. Unrecognized layouts remain in source review with pricing and decisions unavailable. A provider failure must be distinguishable from an unreadable document. |

<details>
<summary>Elmstead after the first reply in offline rehearsal</summary>

![The revised schedule adds Canton. The installer question still needs a separate answer.](docs/assets/elmstead-reply.png)

</details>

## Test and release criteria

1. **Offline regression** — With the local database running, run `TARNFIELD_OFFLINE=1 .venv/bin/python -m unittest discover`. Check supported and contradictory claims, uncertain protections, promises versus actual delivery, correction order and role restrictions. Verify no sample name or ID is needed to decide a case.
2. **Browser walkthrough** — Check desktop and phone layouts, evidence links, outstanding questions after each reply, role changes, prior decision records and the final owner. Exercise local search separately from model-backed chat.
3. **Remaining live check** — With a separately approved budget, run a fresh submission, broker reply and follow-up through the final release. See the [current verification record](docs/testing.md) for the hosted case and separate Studio runs. Have a reviewer compare each material fact and recommendation to its cited source. Record unsupported statements, withheld valid answers, latency and costs separately. Recheck the earlier decision after changing a source. Stop release for unsupported material advice, an unauthorized decision or a broken audit trail.
4. **Pilot validation** — Agree the current guide and staff authority with underwriting. Validate identity and access, data isolation, recovery and reconciliation with the real policy system before operational use. Measure time to first meaningful reply, broker waiting time and rework separately. The exercise establishes no turnaround improvement.
