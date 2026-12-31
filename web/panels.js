// The local mailbox and action log have different clocks. Preserve thread order by
// revision. Each outgoing message follows the broker email it answered.
function mailItems() {
  const r = record;
  return r.messages.flatMap((m) => [
    {
      from: r.contact,
      to: "Tarnfield",
      body: m.body,
      ref: "r" + m.revision + "-email",
      time: date(m.received, true),
      rev: m.revision,
      files: m.files,
    },
    ...r.deliveries
      .filter((d) => d.revision === m.revision)
      .map((d) => ({
        from: who(d.actor),
        to: r.contact,
        body: d.payload.text,
        rev: m.revision,
        ref: "sent-" + d.operation_id,
        time: date(d.sent, true),
        files: [],
        out: true,
      })),
  ]);
}
function brokerText(message) {
  const blocks = message.body.trim().split(/\r?\n\r?\n/);
  if (
    blocks.length > 1 &&
    blocks.at(-1).split(/\r?\n/)[0].trim() === record.contact
  )
    blocks.pop();
  return blocks.join("\n\n");
}
function mailMessage(m, open) {
  const initials = m.from
    .split(/\s+/)
    .slice(0, 2)
    .map((s) => s[0])
    .join("");
  const [body, ...tail] = m.body.trim().split(/\r?\n\r?\n/);
  const signature =
    tail.at(-1)?.startsWith(m.from + "\n") ||
    tail.at(-1)?.startsWith(m.from + "\r\n")
      ? tail.pop()
      : "";
  const names = signature ? signature.split(/\r?\n/) : [];
  const text = [body, ...tail].join("\n\n");
  return `<article class="mailItem ${m.out ? "outbound" : ""}" data-ref="${esc(m.ref)}">
    <details ${open ? "open" : ""}>
      <summary><span class="senderIcon">${esc(initials)}</span>
        <span class="mailFrom"><strong>${esc(m.from)}</strong><small>To ${esc(m.to)}</small></span>
        <span class="mailTime" title="${esc(m.time)} ET">${m.out ? "Sent" : esc(m.time.split(", ")[0])}<small>${m.out ? "Rev " + m.rev : esc(m.time.split(", ")[1])}</small></span>${icon("ChevronDown")}
        <span class="snippet">${esc(text)}</span>
      </summary>
      <p>${esc(text)}</p>
      ${signature ? `<div class="signature">${esc(names[0])}<small>${esc(names.slice(1).join(" "))}</small></div>` : ""}
      ${m.files.length ? `<div class="mailFiles"><small>${m.files.length} ${m.files.length === 1 ? "attachment" : "attachments"}</small>${each(m.files, (d) => srcButton("r" + m.rev + "-a" + d.ordinal, d.filename))}</div>` : ""}
    </details>
  </article>`;
}
function thread() {
  const r = record,
    v = r.state,
    items = mailItems();
  const selected = deskChat?.doc || selectedDoc;
  const focus = items.some((x) => x.ref === selected)
    ? selected
    : items.at(-1).ref;
  const canAsk =
    !r.sourceReview &&
    actor === "sarah" &&
    !r.complete &&
    !keys(v.decisions).length &&
    keys(data.questions).some((k) => !v.questions[k]);

  const notices =
    actor === "morgan"
      ? entries(v.requests).filter(([line, info]) => {
          const decision = v.decisions[line],
            sent = v.responses[line]?.details;
          return (
            (!sent || (sent.outcome === "interest" && decision)) &&
            (decision || info.request === "interest") &&
            (line === "package" || v.split)
          );
        })
      : [];
  return `<div class="narrow correspondence">
    <div class="panelIntro"><h2>Broker mail <span>${items.length}</span></h2><small>${esc(r.messages[0].sender)}</small></div>
    <div class="mailList">${each(items, (x) => mailMessage(x, x.ref === focus))}</div>
    <div class="mailActions">${canAsk ? btn("ask", "Ask broker", "soft", "Mail") : ""}${each(notices, ([line]) => btn("respond:" + line, line === "package" ? "Review reply" : "Review " + label(line).toLowerCase() + " reply", "soft", "Mail"))}</div>

  </div>`;
}
function historyView() {
  const titles = {
    received: ["Mail", "Submission received"],
    source_handoff: ["FileText", "Evidence shared with underwriting"],
    source_reviewed: ["Check", "Source review complete"],
    reply: ["Mail", "Broker replied"],
    agent_report: ["ClipboardList", "Analysis completed"],
    review: ["Check", "Evidence reviewed"],
    document_review: ["FileText", "Document checked"],
    team_question: ["Inbox", "Internal question"],
    team_reply: ["Inbox", "Internal reply"],
    team_closed: ["Check", "Question closed"],
    questions_sent: ["Mail", "Clarification sent"],
    answer_verified: ["Check", "Answer verified"],
    decision: ["ClipboardList", "Decision"],
    policy_recorded: ["FileText", "Policy record saved"],
    handoff_accepted: ["Check", "Referral accepted"],
    broker_answer: ["Mail", "Broker reply sent"],
    split_approved: ["Check", "Separate handling approved"],
  };
  let previous = "";
  const events = each([...record.history].reverse(), (h) => {
    const d = h.details,
      [glyph, name] = titles[h.kind] || ["Clock3", label(h.kind)];
    const stamp = date(h.created, true);
    const day = stamp.split(", ")[0];
    const group = day === previous ? "" : `<div class="dayLabel">${day}</div>`;
    previous = day;
    const incoming = ["received", "reply"].includes(h.kind);
    const msg = record.messages.find((m) => m.revision === h.revision);
    const desc =
      h.kind === "agent_report"
        ? d.handoff
          ? d.replay
            ? "Saved analysis verified against the original sources."
            : record.sourceReview
              ? "Source checks complete. Human review required."
              : "Analysis verified."
          : "Advice withheld. Check the evidence."
        : incoming && msg
          ? record.contact +
            " · " +
            msg.files.length +
            (msg.files.length === 1 ? " attachment" : " attachments")
          : d.reason ||
            d.topics?.map(label).join(" · ") ||
            d.policy_id ||
            label(d.outcome);
    const heading =
      incoming && h.revision > 1
        ? "Broker replied"
        : h.kind === "decision"
          ? label(d.action) + (d.recipient ? " to " + who(d.recipient) : "")
          : name;
    const link =
      h.kind === "decision"
        ? actor === "sarah"
          ? ""
          : btn("audit:" + h.sequence, "Inspect decision", "source", "FileText")
        : incoming && msg
          ? btn(
              "source:r" + h.revision + "-email",
              "View message",
              "source",
              "Mail",
            )
          : d.operation &&
              deskChat &&
              record.deliveries.some((x) => x.operation_id === d.operation)
            ? btn(
                "mailSent:" + d.operation,
                "View sent message",
                "source",
                "Mail",
              )
            : "";
    return (
      group +
      `<section class="event"><span class="eventIcon ${glyph === "Check" ? "complete" : ""}">${icon(glyph)}</span>
      <div><div class="eventHeading"><h3>${esc(heading)}</h3><small>${esc(stamp.split(", ")[1])}</small></div>
      <small>${esc(who(h.actor))} · Revision ${h.revision}</small>
      ${desc ? "<p>" + esc(desc) + "</p>" : ""}${link}</div></section>`
    );
  });
  return `<div class="narrow activity"><div class="panelIntro"><h2>File history</h2><small>Latest first · Eastern time</small></div>
 ${events}<small class="simulationNote">History shows when each action was recorded. Mail uses the sender’s timestamp.</small></div>`;
}
function displayDue(due) {
  if (!due) return "Not specified";
  return /AM|PM|noon/i.test(due) ? due + " ET" : due;
}
function dateOnly(iso) {
  if (!iso) return "Unknown";
  return new Date(iso.slice(0, 10) + "T12:00:00Z").toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
}
function issueAge(report, source = reportKey()) {
  const revision = Number(source.split("-")[0].slice(1));
  const received = record.messages.find(
    (m) => m.revision === revision,
  )?.received;
  const age =
    received &&
    Math.round(
      (Date.parse(received.slice(0, 10)) - Date.parse(report.issued)) /
        86400000,
    );
  return age;
}
function reportNote(report, source) {
  if (report?.status !== "stale_issue")
    return label(report?.status) + ". Check the dates and coverage period.";
  const age = issueAge(report, source);
  return (
    (age > 90
      ? "The report was " +
        age +
        " days old on arrival, " +
        (age - 90) +
        " " +
        (age === 91 ? "day" : "days") +
        " over the limit."
      : "The report falls outside the 90-day limit.") +
    " Ask for a new report covering five years."
  );
}
function reportDates(report, source) {
  const age = issueAge(report, source);
  const fields = [
    ["Issued", dateOnly(report.issued)],
    [
      "Age at receipt",
      Number.isFinite(age) && age >= 0 ? age + " days" : "Check dates",
    ],
    ["Issue limit", "90 days"],
  ];
  return `<dl class="reportDates">${each(fields, ([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`)}</dl>`;
}
function allocation(buildings, contents) {
  const sum = buildings + contents;
  if (!(sum > 0) || buildings < 0 || contents < 0) return "";
  const pct = (100 * buildings) / sum;
  return `<figure class="allocation"><figcaption><span>Buildings <b>${currency(buildings)}</b></span><span>Contents <b>${currency(contents)}</b></span></figcaption>
 <svg width="100%" height="8" aria-hidden="true"><rect width="100%" height="8" fill="#d9ba96"/><rect width="${pct}%" height="8" fill="#537768"/></svg></figure>`;
}
// Display only. The backend checks authority on every decision.
function authorityBands(tier, verified, limits) {
  const low = currency(limits.underwriter), high = currency(limits.senior);
  const ranges = [
    ["Underwriter", "Up to " + low],
    ["Senior", "Over " + low + " to " + high],
    ["Chief review", "Above " + high],
  ];
  return `<figure class="authorityBands"><figcaption>Property value · ${verified ? "Verified" : "Provisional"}</figcaption><ol>${each(ranges, ([owner, range], i) => `<li ${i === tier ? 'aria-current="true"' : ""}><strong>${owner}</strong><span>${range}</span></li>`)}</ol></figure>`;
}
function requestSummary(r) {
  const note = r.messages[0].body.trim().split(/\r?\n/)[0];
  const opening = note.match(/^.{1,190}?[.!?](?=\s|$)/)?.[0] || note;
  return r.contact.split(" ")[0] + " wrote, “" + opening + "”";
}
function analysisPanel() {
  const r = record,
    result = r.state.recommendation?.details,
    h = reportFor(intakeContext());
  if (r.sourceReview)
    return `<section class="intelligence"><h2>Source review</h2><p>These documents require manual reconciliation. No terms can be issued from this review.</p>${h ? each(h.findings, (f) => observation(f.next_step, f.reason, f.source_ids)) : esc(reviewSummary(result)) + reviewIssues(result) + checkedFindings(result)}</section>`;
  const sources = docs(),
    t = r.checks,
    s = t.schedules[scheduleKey()],
    report = t.reports[reportKey()];
  const tests = [
    [
      "Property schedule",
      currency(s.subtotal_usd) +
        " · " +
        s.sites +
        (s.sites === 1 ? " site" : " sites") +
        " · " +
        s.buildings +
        (s.buildings === 1 ? " building" : " buildings") +
        (s.city_differences.length
          ? " · Check " + s.city_differences.join(", ")
          : ""),
      scheduleKey(),
    ],
    [
      "Claims history",
      report
        ? report.status === "stale_issue"
          ? reportNote(report)
          : label(report.status)
        : "A readable report is missing.",
      reportKey(),
    ],
    [
      "Authority",
      t.authority.complete_inventory
        ? "Check the insured value and any appetite exceptions against the guide."
        : "Verify all locations and values before confirming authority.",
      null,
    ],
  ];
  return `<div class="intelligence"><div class="panelIntro"><h2>File analysis</h2><small>Revision ${r.rev} · ${sources.length} documents</small></div>
    <div class="checkList">${each(tests, ([name, body, key]) => `<div><strong>${name}</strong><p>${esc(body)}</p>${key ? cite(key) : '<a class="source" href="' + guideUrl() + '" target="_blank" rel="noopener">Appetite guide</a>'}</div>`)}</div>
    <div class="chatChecks">${guidance(true)}</div>
    <div class="analysisRun">${chatBadge(h ? (result.replay ? "Verified replay" : currentAdvice(intakeContext()) ? "Live analysis" : "Earlier analysis") : result ? "Advice withheld" : "Document checks")}
    ${
      h
        ? `<details><summary>${h.findings.length} findings · ${result.reader_output.observations.length} observations</summary>
    <p>${result.replay ? "Recorded findings checked against the original submission." : currentAdvice(intakeContext()) ? "Evidence and recommendations checked." : "This analysis predates later activity. Check the most recent review and decisions in History."}</p>
    <div class="mini"><strong>Original request</strong><p>${esc(h.request_excerpt)}</p>${findingLink(h.request_source)}</div>
    ${h.unsent_broker_question && currentAdvice(intakeContext()) && !keys(r.state.questions).length && !r.state.review ? `<div class="mini"><strong>Suggested question · Unsent</strong><p>${esc(h.unsent_broker_question)}</p><small>The email draft uses your selected questions.</small></div>` : ""}
    ${each(h.findings, (f) => `<div class="mini"><strong>${esc(label(f.owner_role))} · ${esc(label(f.scope))}</strong><p>${esc(f.next_step)}</p><small>${esc(f.rule_ids.join(", "))}</small>${each(f.source_ids, findingLink)}</div>`)}
    <h3>Source observations</h3>${each(result.reader_output.observations, (x) => `<div class="mini"><strong>${esc(label(x.field))}</strong><p>${esc(x.value)}</p>${each(x.source_refs, findingLink)}</div>`)}</details>`
        : `<p>${result ? esc(reviewSummary(result)) : "These checks use the submitted documents and the appetite guide."}</p>${checkedFindings(result)}`
    }
    ${reviewIssues(result)}
    </div></div>`;
}
