// Rebuild the conversation in case-event order. Archived content is read-only.
// The live action surface is rendered separately from the latest server snapshot.
function eventDate(stamp) {
  return new Date(
    String(stamp)
      .replace(/^(\d{4}-\d\d-\d\d) /, "$1T")
      .replace(/([+-]\d\d)$/, "$1:00"),
  );
}
function dayOfTurn(stamp) {
  return eventDate(stamp).toLocaleDateString("en-US", {
    timeZone: "America/New_York",
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}
function turnTime(stamp) {
  return stamp && Number.isFinite(eventDate(stamp).getTime())
    ? `<time datetime="${esc(eventDate(stamp).toISOString())}">${esc(date(eventDate(stamp).toISOString()))} ET</time>`
    : "";
}
function threadDay(stamp) {
  return `<div class="threadDay">${esc(dayOfTurn(stamp))}</div>`;
}
function eventMessage(e, ctx) {
  const d = e.details,
    r = ctx.r,
    person = who(e.actor),
    line = label(d.line).toLowerCase();
  const topics = (d.topics || []).map((k) => label(k).toLowerCase());
  const message = r.messages.find((m) => m.revision === e.revision);
  let title = "",
    text = d.reason || "",
    detail = "";
  switch (e.kind) {
    case "source_handoff":
      title = person + " shared the evidence review with Morgan.";
      break;
    case "source_reviewed":
      title = person + " completed the evidence review.";
      break;
    case "received":
    case "reply": {
      if (!message) return "";
      const count = message.files.length;
      title =
        r.contact +
        (e.revision === 1 ? " submitted the request" : " replied") +
        (count
          ? " with " + count + (count === 1 ? " attachment" : " attachments")
          : "") +
        ".";
      text = brokerText(message);
      break;
    }
    case "agent_report": {
      if (e.sequence === r.state.snapshot.at(-1)) return "";
      const info = d.handoff;
      title = info ? "Analysis complete." : "Manual review needed.";
      if (!info) {
        text = reviewSummary(d);
        if (!d.supported_findings?.length) break;
      } else text = info.request_excerpt || "";
      const relevant = (info?.findings || d.supported_findings).filter(
        (f) =>
          actor === "alex" ||
          f.owner_role === (actor === "sarah" ? "assistant" : "underwriter"),
      );
      detail = each(
        relevant,
        (f) =>
          `<li>${sentence(f.next_step)} ${sentence(f.reason)}<small>${esc(f.source_ids.map((id) => sourceDescription(id, r)).join(" · "))}</small></li>`,
      );
      break;
    }
    case "questions_sent": {
      // The current waiting response provides a single link to this delivery.
      if (
        e.sequence === r.state.snapshot.at(-1) &&
        isIntake(ctx) &&
        ctx.pending.some((k) => r.state.questions[k].operation === d.operation)
      )
        return "";

      title =
        person +
        " asked " +
        r.contact +
        " about " +
        new Intl.ListFormat("en").format(topics) +
        ".";
      text =
        r.deliveries.find((x) => x.operation_id === d.operation)?.payload
          .text || "";
      break;
    }
    case "answer_verified":
      title = person + " verified " + label(d.topic).toLowerCase() + ".";
      break;
    case "review":
      title =
        person + " reviewed the evidence and shared it with underwriting.";
      break;
    case "decision":
      title =
        person +
        (d.action === "refer"
          ? " referred " + line + " to " + who(d.recipient)
          : " recorded a decision to " +
            label(d.action).toLowerCase() +
            " " +
            line) +
        ".";
      break;
    case "split_approved":
      title = person + " approved separate reviews for property and liability.";
      break;
    case "handoff_accepted":
      title = person + " accepted the " + line + " referral.";
      break;
    case "document_review":
      title =
        person +
        " checked the " +
        label(d.coverage).toLowerCase() +
        " document.";
      break;
    case "broker_answer":
      title = person + " sent " + r.contact + " the " + line + " response.";
      text =
        r.deliveries.find((x) => x.operation_id === d.operation)?.payload
          .text || label(d.outcome);
      break;
    case "policy_recorded":
      title = "The decision was saved to the policy record.";
      break;
    default:
      return "";
  }
  return `<section class="recordedStep"><small>${turnTime(e.created)} · Revision ${e.revision}</small><strong>${esc(title)}</strong>${text && ["broker_answer", "questions_sent"].includes(e.kind) ? `<details><summary>Sent email ${icon("ChevronDown")}</summary><p>${esc(text)}</p></details>` : text ? `<p>${esc(text)}</p>` : ""}${detail ? `<ul>${detail}</ul>` : ""}</section>`;
}
function sourceDescription(id, r) {
  const doc = /^r(\d+)-a(\d+)(?:-p(\d+))?/.exec(id);
  if (doc) {
    const file = r.messages
      .find((m) => m.revision == doc[1])
      ?.files.find((f) => f.ordinal == doc[2]);
    if (file) return file.filename + (doc[3] ? " · p. " + doc[3] : "");
  }
  return id.endsWith("-email") ? "Broker email" : label(id);
}
// Store only displayed text for local lookups and workflow controls. This cache
// never becomes model evidence or an authority for a form, action or decision.
function cacheKey() {
  return (
    "tarnfield:transcript:" +
    JSON.stringify([actor, ...record.state.snapshot.slice(0, 3)])
  );
}
function readTranscript() {
  try {
    return JSON.parse(sessionStorage.getItem(cacheKey()) || "[]");
  } catch {
    return [];
  }
}
function rememberText(t) {
  if (t.error || !t.transcript || t.restored) return;
  const saved = readTranscript(),
    token = record.state.snapshot;
  if (t.id && saved.some((x) => x.id === t.id)) return;
  const item = {
    id: t.id,
    created: t.created,
    q: t.q,
    text: t.transcript,
    rev: record.rev,
    event: token.at(-1),
  };
  try {
    sessionStorage.setItem(cacheKey(), JSON.stringify([...saved, item]));
  } catch {
    /* Server-backed history remains available. */
  }
}
// Capture the words the reviewer saw before the next action replaces the live
// brief. Keep archived content inert, separate from the shared event record.
function briefKey(sequence) {
  return cacheKey() + ":brief:" + sequence;
}
function rememberBrief() {
  const sequence = record.state.snapshot.at(-1);
  const content = [
    ...document.querySelectorAll(
      ".startBrief > .briefTitle,.startBrief > .chatLead,.startBrief > .noAdvice,.startBrief .chatChecks .finding,.startBrief .pendingGroup li,.startBrief .nextMove > p",
    ),
  ];
  const lines = content
    .map((el) => {
      const copy = el.cloneNode(true);
      copy
        .querySelectorAll("button,a,details,.briefSources")
        .forEach((n) => n.remove());
      copy.querySelectorAll("h3").forEach((n) => n.append(" — "));
      return copy.textContent.trim();
    })
    .filter(Boolean);
  if (!lines.length) return;
  try {
    sessionStorage.setItem(
      briefKey(sequence),
      JSON.stringify({
        manual: !!document.querySelector(".startBrief .manualLabel"),
        lines: [...new Set(lines)],
      }),
    );
  } catch {}
}
function previousBrief(e) {
  try {
    const item = JSON.parse(sessionStorage.getItem(briefKey(e.sequence)));
    const lines = item?.lines || item;
    if (!Array.isArray(lines) || !lines.length) return "";
    return (
      '<section class="recordedStep pastBrief"><small>' +
      (item.manual ? "Manual review" : "Tarnfield Agent") +
      " · " +
      turnTime(e.created) +
      "</small><strong>" +
      esc(lines[0]) +
      "</strong>" +
      each(lines.slice(1), (line) => "<p>" + esc(line) + "</p>") +
      "</section>"
    );
  } catch {
    return "";
  }
}
function conversationHistory(ctx) {
  const { r, v } = ctx,
    last = v.snapshot.at(-1),
    cached = readTranscript();
  const older = (r.conversation || [])
    .filter((t) => t.at_event !== last)
    .map((t) => ({
      id: t.turn,
      created: t.created,
      event: t.at_event,
      q: t.question,
      rev: t.revision,
      text:
        cached.find((x) => x.id === t.turn)?.text ||
        t.answer ||
        "There was no verified answer at this point.",
    }));
  const past = [...older, ...cached.filter((t) => !t.id && t.event < last)];
  const timeline = [];
  for (const e of r.history) {
    const html = eventMessage(e, ctx);
    if (html) timeline.push({ stamp: e.created, html });
    if (e.sequence !== last) {
      const brief = previousBrief(e);
      if (brief) timeline.push({ stamp: e.created, html: brief });
    }
    for (const t of past
      .filter((t) => t.event === e.sequence)
      .sort((a, b) => eventDate(a.created) - eventDate(b.created))) {
      timeline.push({
        stamp: t.created,
        html: `<section class="pastTurns"><div class="myQuestion">${esc(t.q)}</div><small>Tarnfield Agent · ${turnTime(t.created)} · Revision ${t.rev}</small><p>${esc(t.text)}</p></section>`,
      });
    }
  }
  if (
    r.rev === 1 &&
    !past.length &&
    r.history.every((e) => ["received", "agent_report"].includes(e.kind)) &&
    r.history.filter((e) => e.kind === "agent_report").length <= 1
  )
    return "";
  // The most recent inspection is the current turn. Keep prior completions in context.
  for (const item of (r.inspections || []).slice(0,-1)) {
    const event=r.history.find(e=>e.kind==="decision" && e.sequence===item.decision);
    if (event) timeline.push({
      stamp:item.completed,
      html:`<section class="pastTurns inspectionPast"><small>Inspection complete · ${turnTime(item.completed)}</small><p>${inspectionMessage(event)}</p></section>`,
    });
  }
  if (r.inspections?.length>1) timeline.sort((a,b)=>eventDate(a.stamp)-eventDate(b.stamp));
  let day = "";
  const body = each(timeline, ({ stamp, html }) => {
    const title = day !== dayOfTurn(stamp) ? threadDay(stamp) : "";
    day = dayOfTurn(stamp);
    return title + html;
  });
  return body
    ? `<div class="threadHistory" role="region" aria-label="Earlier conversation">${body}</div>`
    : "";
}
function openingReview(ctx, outcome, advice, flags, actions) {
  const { r, t, topics } = ctx;
  const current = currentAdvice(ctx) && reportFor(ctx);
  const tasks = current ? roleFindings(ctx) : [];
  const clarify = tasks.some(f => f.suggestion === "clarify");
  const tracking = !clarify && tasks.find(f => f.suggestion === "track_reply");
  const manual = currentAdvice(ctx) && !current;
  const message = brokerText(r.messages[0]).trim();
  let title = outcome.title;
  let headline = requestSummary(r);
  if (topics.length && manual) {
    title = "Document checks";
  } else if (topics.length === 1 && tracking) {
    title = "Follow up with " + firstName();
    headline = tracking.next_step;
  } else if (topics.length > 1) {
    title = topics.length + " questions for " + firstName();
    headline = "Before handoff, confirm " + new Intl.ListFormat("en").format(
      topics.map(k => label(k).toLowerCase())) + " with " + r.contact + ".";
  } else if (topics.length) {
    title = "One question for " + firstName();
  } else if (clarify) {
    title = "Check with " + firstName() + " before handoff";
  }
  const due = r.due
    ? "Reply requested " +
      r.due +
      (/^(Today|This week)$/i.test(r.due) ? "" : " ET")
    : "";
  const email = `<details class="brokerOpening"><summary aria-label="Read the broker email from ${esc(r.contact)}${due ? ", "+esc(due) : ""}">${icon("Mail")}<span>${esc(r.contact)}</span>${due ? `<span>${esc(due)}</span>` : ""}${icon("ChevronDown")}</summary>
    <blockquote>${esc(message)}</blockquote>${cite("r1-email")}</details>`;
  const findings = `<div class="chatChecks ${topics.length ? "brokerQuestions" : "reviewPoints"}">${outcome.body}</div>`;
  const next = `<section class="nextMove">${advice}${actions}</section>`;
  const summary = `<section class="documentSummary"><h3>On file</h3>${briefFacts(ctx)}
   ${!topics.includes("installer") && r.hints.installer === "customer" ? `<div class="confirmedFact">${icon("Check")}<span>Customers arrange installation directly.</span>${cite(t.application)}</div>` : ""}
   </section>`;
  return `<h2 class="briefTitle">${esc(title)}</h2><p class="requestContext">${esc(headline)}</p>${email}
    ${topics.length ? "" : summary}${findings}${next}
    ${flags ? `<section class="reviewAside"><h3>For underwriting</h3><div class="chatChecks">${flags}</div></section>` : ""}
    ${topics.length ? summary : ""}`;
}
