// The check results determine available actions. Agent advice is read-only.
function scheduleChange() {
  const t = record.checks;
  const sets = orderedSources(t.schedules).map(id => [id, t.schedules[id]]);
  if (sets.length < 2) return "";
  return `<div class="changeGrid"><table><caption>Property schedule</caption><thead><tr><th>Source</th><th>Sites</th><th>Buildings</th><th>Subtotal</th></tr></thead><tbody>${each(sets, ([k, x]) => `<tr><td>${btn("source:" + k, "Rev " + k.slice(1).split("-")[0], "source", "Sheet")}</td><td>${x.sites}</td><td>${x.buildings}</td><td>${currency(x.subtotal_usd)}</td></tr>`)}</tbody></table></div>`;
}
// The desk reads the current snapshot. Only the server can accept a review or decision.
function intakeContext() {
  const r = record,
    v = r.state,
    t = r.checks,
    schedule = t.schedules[scheduleKey()];
  const {pending, received: answered} = r.workflow;
  const verified = new Map(
    r.history
      .filter(
        (h) =>
          h.kind === "answer_verified" && !pending.includes(h.details.topic),
      )
      .map((h) => [h.details.topic, h.details.source]),
  );
  const report = t.reports[reportKey()];

  const installerConflict =
    r.topics.includes("installer") ||
    pending.includes("installer") ||
    verified.has("installer");
  // The inbox adapter supplies the initial clarification topics. A new revision is reviewed separately.
  const topics = r.topics.filter(
    (k) => data.questions[k] && !pending.includes(k) && !verified.has(k),
  );
  const hasDecisions = keys(v.decisions).length > 0;
  return {
    r,
    v,
    t,
    schedule,
    report,
    topics,
    pending,
    answered,
    verified,
    installerConflict,
    hasDecisions,
  };
}
function briefFacts(ctx) {
  const {
    r,
    v,
    t,
    schedule: s,
    report,
    installerConflict,
    verified,
    pending,
    answered,
  } = ctx;
  const changed = keys(t.schedules).length > 1 && !t.active_schedule_candidate;
  const confirmed =
    v.review?.details.facts.values_verified &&
    t.authority.complete_inventory &&
    !s.city_differences.length;
  const names = t.requested_cities.length;
  const third =
    installerConflict && !ctx.topics.includes("installer")
      ? [
          "Installer",
          verified.has("installer")
            ? "Verified"
            : answered.includes("installer")
              ? "Reply received"
              : pending.includes("installer")
                ? "Awaiting reply"
                : "Unconfirmed",
          verified.get("installer") ||
            keys(r.answers.installer || {})[0] ||
            t.application,
        ]
      : [
          "Claims history",
          r.hints.scan
            ? "Check scan"
            : report
              ? report.status === "period_covered"
                ? report.lines.length === 2 && !r.hints.scan
                  ? "5 years on file"
                  : "Check coverage"
                : report.status === "stale_issue"
                  ? "Out of date"
                  : label(report.status)
              : docs().some((d) => d.problem)
                ? "Unreadable"
                : "Missing",
          reportKey() || docs().find((d) => d.problem)?.key,
        ];
  const fields = [
    [
      confirmed
        ? "Verified value"
        : changed
          ? "Revised subtotal"
          : "Schedule subtotal",
      currency(s.subtotal_usd),
      scheduleKey(),
    ],
    [
      verified.has("schedule") ? "Sites verified" : "Sites listed",
      names && names !== s.sites
        ? s.sites + " of " + names
        : s.sites +
          " · " +
          s.buildings +
          (s.buildings === 1 ? " building" : " buildings"),
      scheduleKey(),
    ],
    third,
  ];
  return (
    '<div class="briefFacts">' +
    each(
      fields,
      ([name, value, key]) =>
        `<button data-do="${key ? "source:" + esc(key) : "documents"}"><small>${name}</small><strong>${esc(value)}</strong></button>`,
    ) +
    "</div>"
  );
}
function observation(title, text, refs = []) {
  return `<section class="finding"><h3>${esc(title)}</h3><p>${esc(text)}</p><div class="briefSources">${each([...new Set(refs.filter(Boolean))], cite)}</div></section>`;
}
function intakeObservation(ctx, topic) {
  const { r, t, schedule: s, report } = ctx;
  const email = "r1-email",
    app = t.application,
    who = firstName();
  const broken = docs().find((d) => d.problem);
  switch (topic) {
    case "schedule":
      return observation(
        s.city_differences.length === 1
          ? s.city_differences[0] + " is missing from the schedule"
          : "Confirm the active schedule",
        `The schedule lists ${siteSummary(s)}. Confirm ${s.city_differences.join(", ") || "the listed locations"} before using the ${currency(s.subtotal_usd)} subtotal.`,
        [app, scheduleKey()],
      );
    case "installer": {
      if (r.hints.contractConflict)
        return observation(
          "The broker email and application disagree",
          who +
            " says the applicant hires the installer. The application says customers hire the installer directly.",
          [email, app],
        );
      return observation(
        "Who hires the installer?",
        r.hints.conflict
          ? "The email and application differ. Confirm whether the applicant or the customer signs the contract."
          : "Confirm who signs the contract and who pays the installer. The payer may be different from the hiring party.",
        [app, email],
      );
    }
    case "history":
      if (broken && !report)
        return observation(
          "Request a readable claims report",
          (broken.problem.includes("damaged PDF")
            ? broken.filename + " is damaged. "
            : broken.filename + " needs a manual check. ") +
            "Ask for five years of claims history for both lines, issued in the last 90 days.",
          [broken.key, email],
        );
      if (r.hints.scan)
        return observation(
          "Part of the claims report is unreadable",
          "The scanned continuation needs a manual check. Ask for a readable copy before relying on the loss history.",
          [reportKey()],
        );
      if (!report)
        return observation(
          "Claims history isn’t on file",
          "The guide requires five years of claims history for both lines, issued within the last 90 days.",
          [email],
        );
      return observation(
        report.status === "stale_issue"
          ? "The claims report is out of date"
          : "Check the claims reporting period",
        reportNote(report),
        [reportKey()],
      );
    case "building":
      return observation(
        "Confirm how the buildings are used",
        r.hints.workshop
          ? "Check whether production and storage share space. Confirm current operations and fire protection at each location."
          : "Confirm the use, construction and sprinkler protection of each building before applying the appetite guide.",
        [app, scheduleKey(), email],
      );
    default:
      return observation(label(topic), data.questions[topic]);
  }
}
function siteSummary(s) {
  return `${s.buildings} building${s.buildings === 1 ? "" : "s"} at ${s.sites} site${s.sites === 1 ? "" : "s"}`;
}
function waitingTopic(k) {
  return (
    {
      schedule: "Final schedule and values for every location",
      installer: "Who hires and pays the installer",
      history: "Five years of claims history for both lines",
      claim_update: "Current claim status and outstanding amounts",
      building: "Building use, construction and sprinkler protection",
      limits: "Requested liability limits",
    }[k] || label(k)
  );
}
function reviewReason(reason) {
  if (reason === "credits_exhausted") return noAgentCredits;
  if (reason === "agent_busy") return "The agent is busy. Your reply is saved for manual review.";
  if (reason === "conflicting_absence")
    return "The extracted claim summary conflicts with a listed claim. Check each coverage in the loss report. Only document checks are shown.";
  if (reason === "advice_too_long")
    return "A proposed finding exceeded the review limit. Check the cited evidence before proceeding.";
  if (reason === "delivery_record")
    return "I couldn’t verify a delivery in the mail history. Check the thread before treating a message or attachment as received.";
  if (reason === "unsafe_advice")
    return "I withheld the agent’s draft because it didn’t pass the wording checks. You can still review the original documents.";
  if (reason === "unsupported_excerpt")
    return "A quoted passage didn’t match the submitted text. Compare the original documents with the broker’s request.";
  if (reason === "row_fact_mismatch")
    return "The extracted building details didn’t match the original schedule. Compare the location and amounts with the original row.";
  if (reason === "claim_scope_mismatch")
    return "I couldn’t match a claim reference to the correct coverage. Check property and liability separately in the carrier report.";
  if (reason === "claim_amount_mismatch")
    return "The extracted amounts didn’t match the carrier report. Compare paid, outstanding and incurred amounts for each claim.";
  if (
    [
      "unknown_claim",
      "unsupported_claim_status",
      "unsupported_loss_conclusion",
      "missing_claim",
      "claim_status_mismatch",
      "ambiguous_claim",
    ].includes(reason)
  )
    return "The evidence doesn’t establish the claim status. The suggestions below come from document checks only.";
  if (reason === "location_mismatch") return "A location didn’t match the cited evidence. Compare the application with the schedule before proceeding.";
  if (reason === "contract_mismatch") return "The evidence didn’t establish who signed the contract. Check the broker’s latest confirmation.";
  if (reason === "coverage_mismatch") return "A coverage detail didn’t match the submitted wording. Check the request and the application.";
  if (reason === "amount_subject")
    return "I couldn’t match a balance to the same claim number. Check the individual claim rows in the report.";
  if (reason === "review_unavailable")
    return "The second evidence check didn’t finish. I’ve held the recommendation for review.";
  if (reason === "unverified_observation")
    return "The term or installation details didn’t match the source wording. Check the application against the broker’s email.";
  if (["unsupported_meaning", "unsupported_activity", "installation_origin", "protection"].includes(reason))
    return "I held back a recommendation because the cited records didn’t support it. Review the source details below.";
  if (reason === "execution_failed")
    return "The agent run stopped early. You can still review the original documents.";
  if (reason === "unsupported_correspondence")
    return "I couldn’t verify a note against its cited source, so I stopped before preparing a recommendation. The checks below come from the documents and guide.";
  if (reason === "unmapped_advice")
    return "A suggestion went beyond the evidence available for this layout. Review the original email and files directly.";
  if (reason === "wrong_coverage")
    return "The analysis linked a finding to the wrong coverage. Check the affected line in the application.";
  if (reason === "unsupported_request")
    return "The draft didn’t quote the original request exactly. Check the broker’s wording and deadline before replying.";
  if (["invalid_draft", "unrelated_draft", "check_clarification", "invalid_question"].includes(reason))
    return "The proposed question didn’t pass verification. Compare the outstanding items with the latest broker email before sending.";
  if (["inventory_mismatch", "row_amount_mismatch", "row_address_mismatch", "missing_row", "ambiguous_amount"].includes(reason))
    return "The schedule check didn’t reconcile. Compare each site, building and amount against the attached schedule.";
  if (["unsupported_amount", "unsupported_currency"].includes(reason))
    return "An amount or currency couldn’t be verified. Check the figures in the original documents.";
  if (["issue_source_mismatch", "issue_topic_mismatch", "invalid_advice_reference", "invalid_reference", "missing_exception_source"].includes(reason))
    return "A finding didn’t match its cited evidence. Check the original sources before relying on the document checks below.";
  if (["lost_exception", "unknown_clause", "unavailable_action", "missing_reviewer"].includes(reason))
    return "The draft didn’t meet the underwriting guide’s review requirements. Check the exceptions and who can act.";
  if (["missing_source_read", "check_source_access", "manifest_mismatch", "unreadable_claim", "missing_application", "missing_correspondence"].includes(reason))
    return "The analysis couldn’t account for every required source. Check the email and attachments for missing or unreadable evidence.";
  if (["invalid_input", "invalid_reader", "invalid_preparer_output", "malformed_advice", "evidence_required", "missing_checks"].includes(reason))
    return "The agent returned an incomplete review. Verify the documents before acting on the checks below.";
  return "The agent’s recommendation couldn’t be verified. Review the original documents before using the checks below.";
}
function reportSummary(id) {
  const report = record.checks.reports[id.replace(/-p\d+$/, "")];
  const period = report?.periods
    .map((pair) => pair.map(dateOnly).join(" – "))
    .join(", ");
  return period && report.issued
    ? "Issued " + dateOnly(report.issued) + ". Reporting period " + period + "."
    : "Confirm the issue date, reporting period and coverage for both lines.";
}
function answerExcerpt(topic, id) {
  return record.answerExcerpts?.[topic]?.[id]?.join(" ") || "";
}
function requestLabel(topic, sent) {
  if (topic === "history" && sent) {
    const damaged = docs().find(
      (d) =>
        d.rev <= sent.revision &&
        d.problem &&
        sent.payload.text.includes(d.filename),
    );
    if (damaged)
      return (
        "A readable replacement for " +
        damaged.filename +
        " covering five years of claims"
      );
  }
  return waitingTopic(topic);
}
function pendingSummary(r, still) {
  const groups = new Map();
  for (const topic of still) {
    const op = r.state.questions[topic].operation;
    if (!groups.has(op)) groups.set(op, []);
    groups.get(op).push(topic);
  }
  return each([...groups], ([op, topics]) => {
    const sent = r.deliveries.find((d) => d.operation_id === op);
    const link = sent
      ? btn("mailSent:" + op, "View sent email", "source", "Mail")
      : btn("thread", "Broker mail", "source", "Mail");
    return `<section class="pendingGroup">
        <div class="responseLabel"><h3>Awaiting ${esc(firstName())}’s reply</h3>${link}</div>
        <ul>${each(topics, (k) => `<li>${icon("Clock3")}<span>${esc(requestLabel(k, sent))}</span></li>`)}</ul></section>`;
  });
}
function intakeOutcome(ctx) {
  const { r, t, schedule: s, topics, pending, answered, verified } = ctx;
  const name = firstName(),
    last = r.messages.at(-1),
    email = "r" + r.rev + "-email";
  const open = pending.length,
    changes = answered.length;
  const nextFile = data.items.find((x) => x.id !== r.id && x.todo[actor]);
  const next = nextFile
    ? `<button class="soft" data-file="${esc(nextFile.id)}">Next submission</button>`
    : btn("back", "Back to my work", "soft");
  const review = btn("review", "Review evidence", "primary");
  if (open) {
    const still = pending.filter((k) => !answered.includes(k));
    const waiting = pendingSummary(r, still);
    if (changes) {
      const key = answered[0];
      const damaged = key === "history" && r.replacement && !r.reviews.length;
      const accepted =
        key === "history" &&
        r.reviews.some(
          (review) =>
            review.finding === "replaced" &&
            keys(r.answers.history).some((id) =>
              id.startsWith(
                "r" +
                  review.replacement_revision +
                  "-a" +
                  review.replacement_ordinal +
                  "-",
              ),
            ),
        );
      const change = answered
        .map((k) => {
          const refs = keys(r.answers[k]);
          const sourceRev = Number(refs.at(-1).match(/^r(\d+)-/)[1]);
          const passage = answerExcerpt(k, refs.at(-1));
          const replyKey = "r" + sourceRev + "-email";
          if (k === "claim_update" || k === "limits")
            return observation(
              k === "limits"
                ? "Check the requested limits"
                : "Check claim status and reserves",
              passage ||
                (k === "limits"
                  ? "Compare the occurrence and aggregate limits with the application."
                  : "Compare the broker’s update with the carrier report. Keep unconfirmed losses open."),
              [replyKey, ...refs],
            );
          if (k === "building")
            return observation(
              "Check occupancy and protection",
              passage ||
                "Compare the new evidence with the requested building details.",
              [...refs, scheduleKey()],
            );
          if (k === "schedule") {
            const pair = schedulePair(t);
            if (!pair || revisionOf(pair.latest) !== sourceRev)
              return observation("Check the schedule scope", "Match the broker’s reply to the locations and values before selecting a replacement.", [replyKey, ...refs]);
            const old = pair.previous, s = pair.current,
              delta = Number(s.subtotal_usd) - Number(old.subtotal_usd);
            return observation(
              "Schedule changed from " +
                currency(old.subtotal_usd) +
                " to " +
                currency(s.subtotal_usd),
              `${changeNote(ctx)}The revised file lists ${siteSummary(s)}. The subtotal ${delta === 0 ? "is unchanged" : (delta > 0 ? "increased" : "decreased") + " by " + currency(Math.abs(delta))}. Verify the replacement against the original.`,
              [replyKey, ...refs, pair.prior],
            );
          }
          return observation(
            k === "installer"
              ? "Check who contracts with the installer"
              : damaged
                ? "Check the replacement report"
                : "Claims history",
            k === "installer"
              ? passage ||
                  "Check the contract and payment arrangement in the reply."
              : damaged
                ? "Check the applicant and both lines before accepting the new file. You’ll verify the reporting period next."
                : reportSummary(refs.at(-1)),
            [replyKey, ...refs, k === "installer" ? t.application : null],
          );
        })
        .join("");
      const verb = damaged
        ? "Review replacement"
        : key === "schedule"
          ? "Review revised schedule"
          : key === "installer"
            ? "Verify installer details"
            : key === "building"
              ? "Verify building use"
              : key === "claim_update"
                ? "Review claim update"
                : key === "limits"
                  ? "Verify liability limits"
                  : "Verify claims report";
      return {
        title: accepted
          ? "Check the reporting period and coverage"
          : name +
            (changes > 1
              ? " sent " + changes + " updates to check"
              : key === "schedule"
                ? " sent a revised schedule"
                : key === "installer"
                  ? " clarified the installation arrangement"
                  : key === "building"
                    ? " clarified building use"
                    : key === "limits"
                      ? " provided new limit details"
                      : key === "claim_update"
                        ? " sent a claim update"
                        : " sent an updated report"),
        lead: accepted
          ? "You accepted the replacement file. Confirm that it covers the requested claims history."
          : changes > 1
            ? "Check each answer separately. Start with " +
              label(key).toLowerCase() +
              "."
            : "Check the new evidence before closing this question.",
        body: change + waiting,
        cta: btn(damaged ? "replace" : "resolve:" + key, verb, "primary"),
        note:
          changes + " " + (changes === 1 ? "answer" : "answers") + " to verify",
      };
    }
    const unclear =
      pending.includes("schedule") &&
      last.revision > r.state.questions.schedule.asked &&
      !keys(r.answers.schedule || {}).length;
    return {
      title: unclear
        ? "The replacement is still unconfirmed"
        : verified.size
          ? "Part of the request is still open"
          : "You’re done for now",
      lead: unclear
        ? "The broker hasn’t confirmed which schedule applies. Keep the request open."
        : verified.size
          ? "You verified " +
            [...verified.keys()]
              .map((k) => label(k).toLowerCase())
              .join(" and ") +
            ". " +
            name +
            " still needs to answer the " +
            (still.length === 1 ? "question" : "questions") +
            " below."
          : "The file is in Waiting. It will move back to Needs action when " +
            name +
            " replies.",
      body:
        (unclear
          ? observation("Check the broker’s update", brokerText(last), [email])
          : "") + waiting,
      cta: next,
    };
  }
  if (verified.size) {
    const confirmations = [...verified]
      .map(([k, source]) =>
        observation(
          label(k) + " verified",
          r.history
            .filter(
              (h) => h.kind === "answer_verified" && h.details.topic === k,
            )
            .at(-1)?.details.reason || "The answer is on file.",
          [source],
        ),
      )
      .join("");
    return {
      title: "You’ve verified the broker’s answers",
      lead: "Check the updated figures and claims, then share your review with underwriting.",
      body: confirmations,
      cta: review,
    };
  }
  if (r.rev > 1) {
    return {
      title: name + " sent an update",
      lead: "Compare the latest evidence with the submission before handing it off.",
      body:
        observation("Latest broker reply", brokerText(last), [email]) +
        scheduleChange(),
      cta: review,
    };
  }
  if (topics.length) {
    const title =
      "Check with " +
      name +
      " about " +
      new Intl.ListFormat("en").format(
        topics.map((k) => label(k).toLowerCase()),
      );
    const body = topics.map((k) => intakeObservation(ctx, k)).join("");
    return {
      title,
      body,
      cta: btn("canvasDraft", "Draft reply to " + name, "primary", "Mail"),
    };
  }
  return {
    title:
      Number(s.subtotal_usd) > Number(t.authority.limits_usd.senior)
        ? "Check the value for chief review"
        : "The documents are ready to check.",
    lead: requestSummary(r),
    body: guidance(),
    cta: review,
  };
}
// Surface material exceptions at intake. Retain the complete rule list in analysis.
function tarnfieldFlags({ t, report }) {
  let html = "";
  const flagged = t.issues.filter((x) => x.kind === "mandatory_referral");
  const limits = flagged.filter((x) => x.rule === "G2");
  if (limits.length) {
    const occurrence = t.limits_usd.occurrence;
    const reason =
      occurrence > record.hints.glLimit
        ? `The requested ${currency(occurrence)} per occurrence exceeds the ${currency(record.hints.glLimit)} limit in G2.`
        : "The requested liability limits exceed the G2 thresholds.";
    html += observation(
      "Liability requires referral",
      reason +
        " The underwriter can review this while you wait for the broker.",
      limits.map((x) => x.source),
    );
  }
  for (const item of flagged.filter(
    (x, i, arr) =>
      x.rule !== "G2" && arr.findIndex((y) => y.reason === x.reason) === i,
  )) {
    html += observation(
      "Referral required under " + item.rule,
      label(item.reason),
      [item.source],
    );
  }
  if (report)
    for (const claim of t.claims.filter(
      (c) => c.status === "Open" && c.source.startsWith(reportKey() + "-"),
    )) {
      html += observation(
        "Claim " + claim.claim + " remains open",
        currency(claim.outstanding) +
          " outstanding. Check the carrier’s latest position before relying on the loss total.",
        [claim.source],
      );
    }
  return html;
}
function isIntake(ctx) {
  return (
    actor === "sarah" && !ctx.v.review && !ctx.r.complete && !ctx.hasDecisions
  );
}
function chatBody() {
  const ctx = intakeContext(),
    { r, v, pending } = ctx;
  let body;
  if (r.sourceReview) body = uploadedBrief(ctx);
  else if (isIntake(ctx)) {
    const outcome = intakeOutcome(ctx);
    const featured =
      r.rev === 1 &&
      !pending.length &&
      currentAdvice(ctx) &&
      !!roleFindings(ctx).length;
    const advice = preparedBrief(ctx, featured);
    const initial = r.rev === 1 && !pending.length;
    const flags = initial && ctx.topics.length ? tarnfieldFlags(ctx) : "";
    const extra = outcome.cta.includes('data-do="review"')
      ? featured && roleFindings(ctx).some((f) => f.suggestion === "clarify")
        ? btn("ask", "Choose broker questions", "quiet")
        : ""
      : btn(
          "review",
          pending.length ? "Start a partial review" : "Review evidence",
          "quiet",
        );
    const intro = `<p class="briefTitle">${sentence(outcome.title)}</p>
  ${outcome.lead ? `<p class="chatLead">${esc(outcome.lead)}</p>` : ""}
  `;
    const actions = `<div class="quickWork">${outcome.cta}${extra}</div>`;
    body = initial
      ? openingReview(ctx, outcome, advice, flags, actions)
      : `${intro}${advice}<div class="chatChecks">${outcome.body}</div>${actions}`;
  } else body = caseAdvice(ctx);
  const manual = currentAdvice(ctx) && !reportFor(ctx);
  const history = conversationHistory(ctx);
  const moment = r.inspections?.at(-1)?.completed || r.history.at(-1).created;
  return `<div class="startBrief">
    <div class="chatHeading"><h1 tabindex="-1">${esc(r.name)}</h1></div>
    <small class="byline">${esc(r.agency)}<b>·</b>${r.sourceReview ? "Source review" : "Property &amp; general liability"}<span class="briefRef"><b>·</b>${esc(r.id)}</span></small>
    ${history}
    <div class="chatOrigin">${manual ? `<div class="voice manualLabel">${icon("ClipboardList")}<strong>Manual review</strong></div>` : chatBadge("")}<span class="currentMoment">${history ? "Latest · " : ""}${esc(dayOfTurn(moment))} · ${turnTime(moment)}</span></div>
    ${manual ? `<div class="noAdvice">${esc(reviewSummary(v.recommendation.details))}${reviewIssues(v.recommendation.details)}${checkedFindings(v.recommendation.details)}</div>` : ""}
    ${body}
  </div>`;
}
function uploadedBrief(ctx) {
  const { r } = ctx,
    me = r.todo[actor],
    handoff = reportFor(ctx),
    notes = r.history.filter((e) =>
      ["source_handoff", "source_reviewed"].includes(e.kind),
    );
  const title = r.complete
    ? "Evidence review complete"
    : !me
      ? "Waiting for " + who(r.owner)
      : notes.length
        ? "Check the handoff and record your review"
        : "Review the broker’s request";
  const findings = roleFindings(ctx);
  const request = handoff?.request_excerpt || brokerText(r.messages[0]);
  const action = me
    ? btn(
        "sourceNote",
        notes.length ? "Record review" : "Share review with Morgan",
        "primary",
      )
    : btn("back", "Back to my work", "soft");
  return `<p class="briefTitle">${esc(title)}</p>
   <p class="chatLead">${r.complete ? "The notes are saved. No terms were issued." : r.policyPending ? "No approved guide covers this submission date. Review the evidence only. Decisions remain disabled." : "This document layout needs human verification. Pricing and coverage decisions are unavailable for this file."}</p>
   <div class="chatChecks brokerQuestions">
   ${!notes.length ? observation("Broker request", request, ["r1-email"]) : ""}
   ${each(findings, (f) => observation(f.next_step, f.reason, f.source_ids))}
   </div><div class="quickWork">${action}${btn("documents", "View sources", "quiet", "Files")}</div>`;
}
function promptGroup() {
  if (record.sourceReview) return "";
  const r = record,
    s = r.checks.schedules[scheduleKey()];
  const focus = r.topics.includes("installer")
    ? "What’s the installer rule?"
    : r.topics.includes("history")
      ? prompts.history
      : prompts.schedule;
  const latest = keys(r.answers).find((k) => keys(r.answers[k]).length);
  const changePrompt =
    latest === "installer" || r.hints.conflict
      ? "What did the broker confirm about installation?"
      : latest === "history" || keys(r.checks.reports).length > 1
        ? prompts.history
        : "What changed in the schedule?";
  if (
    actor === "alex" ||
    r.complete ||
    (actor === "sarah" && r.state.review) ||
    (!r.todo[actor] && keys(r.state.decisions).length)
  )
    return "";
  const options = [
    ...new Set([
      ...(r.state.review ? [prompts.authority] : []),
      r.rev > 1
        ? changePrompt
        : s.city_differences.length === 1
          ? "Why is " + s.city_differences[0] + " missing?"
          : s.city_differences.length
            ? "Why don’t the locations match?"
            : focus,
      actor === "sarah" &&
      (r.topics.includes("installer") || r.state.questions.installer) &&
      !r.state.review
        ? s.city_differences.length
          ? "What’s the installer rule?"
          : prompts.authority
        : prompts.history,
      prompts.schedule,
      prompts.authority,
      prompts.request,
      prompts.next,
    ]),
  ].filter((q) => !deskChat.turns.some((t) => t.q === q && !t.error));
  return each(options.slice(0, 2), (q) =>
    btn("suggest:" + encodeURIComponent(q), q, "promptPill"),
  );
}
// Keep the current task mounted while the reviewer reads a source or asks a question.
let taskObserver;
function watchTask(form) {
  taskObserver?.disconnect();
  taskObserver = new IntersectionObserver(
    ([entry]) => {
      if (form.isConnected && $(".taskReturn"))
        $(".taskReturn").hidden = entry.isIntersecting;
    },
    { root: $(".chatScroll"), rootMargin: "45px 0px" },
  );
  taskObserver.observe(form);
}
function taskForm(title, body, action, save) {
  if (!deskChat) return modal(title, body, action, save);

  if (compactDesk.matches && deskChat.open) closeDock();
  const existing = $(".taskForm");
  if (existing) {
    if (existing.querySelector("h2").textContent !== title)
      toast("Finish or cancel the open task first.");
    existing.scrollIntoView({ block: "start" });
    return false;
  }
  const form = document.createElement("form");
  form.className = "taskForm";
  form.innerHTML = `<div class="between"><h2 tabindex="-1">${esc(title)}</h2>${chatIcon("endTask", "Close task", "X")}</div>
    ${body}<div role="alert" class="taskError"></div>
    <div class="taskFooter">${btn("endTask", "Cancel", "quiet")}<button type="submit" class="primary">${esc(action)}</button></div>`;
  if (["Email draft", "Preview reply"].includes(title))
    form.classList.add("emailCompose");
  $(".turns").appendChild(form);
  contextualGuide();
  form.addEventListener("focusin", ({ target }) => {
    if (
      target.matches(
        "input:not([type=hidden]), select, textarea, h3, .sourceGroup button",
      )
    )
      form.resumeAt = target;
  });
  watchTask(form);
  $(".promptGroup").hidden = true;
  $(".taskReturn").hidden = true;
  $(".taskReturn").textContent = form.classList.contains("emailCompose")
    ? "Back to email"
    : "Back to review";
  // Explain an incomplete field next to the input and keep the draft intact.
  form.noValidate = true;
  function clearHint() {
    form.querySelector(".errorHint")?.remove();
    form.querySelector("[aria-invalid]")?.removeAttribute("aria-invalid");
    form
      .querySelector("[aria-describedby=fieldError]")
      ?.removeAttribute("aria-describedby");
  }
  form.addEventListener("input", clearHint);
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (busy) return;
    clearHint();
    const missing = [...form.querySelectorAll("[required]")].find(
      (el) => !el.validity.valid || !el.value.trim(),
    );
    if (missing) {
      const hint = document.createElement("div");
      hint.id = "fieldError";
      hint.className = "errorHint";
      hint.role = "alert";
      hint.textContent =
        missing.name === "identity"
          ? "Check the applicant, coverage and term before sharing the review."
          : missing.name === "manual"
            ? "Confirm that you checked the evidence before recording this decision."
            : missing.name === "excerpt"
              ? "Include the broker’s exact instruction."
              : "Add a note explaining your review.";
      const label = missing.closest("label");
      label.after(hint);
      missing.setAttribute("aria-invalid", "true");
      missing.setAttribute("aria-describedby", hint.id);
      missing.focus({ preventScroll: true });
      label.scrollIntoView({
        block: "center",
        behavior: still.matches ? "instant" : "smooth",
      });
      return;
    }
    const submit = form.querySelector("[type=submit]"),
      error = form.querySelector(".taskError"),
      original = submit.textContent;
    try {
      busy = true;
      submit.disabled = true;
      submit.textContent = original.startsWith("Send") ? "Sending…" : "Saving…";
      error.textContent = "";
      await save(Object.fromEntries(new FormData(form)));
    } catch (err) {
      error.textContent = err.message;
      error.scrollIntoView({ block: "nearest" });
    } finally {
      busy = false;
      submit.disabled = false;
      submit.textContent = original;
    }
  };
  form.querySelector("h2").focus({ preventScroll: true });
  form.scrollIntoView({
    block: "start",
    behavior: still.matches ? "instant" : "smooth",
  });
  return form;
}
