/* File lookup uses current evidence and guide clauses only. No model or external I/O. */
function topicFor(raw) {
  const q = raw.toLowerCase();
  if (
    /authority|refer|approv|escalat|quote|declin|senior|who can|who should|riley|jamie|morgan|blocked/.test(
      q,
    )
  )
    return "authority";
  if (/install|fitting|contractor/.test(q)) return "installer";
  if (/claim|loss|histor|report|carrier/.test(q)) return "history";
  if (
    mentionsSite(q) ||
    /locat|site|propert|address|building|warehous|value|total|tiv|schedul|\$|million|stock|contents|missing|changed/.test(
      q,
    )
  )
    return "schedule";
  if (/limit|coverage|liability/.test(q)) return "limits";
  if (/broker|request|deadline|due|when|email/.test(q)) return "request";
  return "file";
}
function fileAnswer(raw, forcedTopic) {
  const r = record,
    t = r.checks,
    s = t.schedules[scheduleKey()],
    v = r.state,
    report = t.reports[reportKey()],
    amount = Number(s.subtotal_usd),
    topic = forcedTopic || topicFor(raw);
  let visual = "";
  let resultTitle =
    topic === "file" ? "From the submission" : data.teamTopics[topic];
  const refs = new Set(),
    lines = [],
    clause = [];
  const add = (text, ...sources) => {
    lines.push(text);
    for (const k of sources) if (k) refs.add(k);
  };
  const rule = (k) => {
    if (t.rules[k]) clause.push(k + " · " + t.rules[k]);
  };
  const emails = r.messages.map((m) => ({
    id: "r" + m.revision + "-email",
    text: brokerText(m),
  }));
  const current = emails.at(-1);
  const approved =
    v.review?.details.facts.values_verified &&
    t.authority.complete_inventory &&
    !s.city_differences.length;
  if (
    /what (?:should i|do i|is missing|is next)|next step|still open|outstanding question|what.s missing|what.s left|what.s next/.test(
      raw.toLowerCase(),
    )
  ) {
    resultTitle = "Your next step";
    add(
      r.todo[actor] ||
        r.waiting[actor] ||
        (r.complete ? "Review complete." : "No task assigned to your profile."),
    );
    for (const k of keys(v.questions))
      add(
        label(k) +
          " · " +
          (keys(r.answers[k]).length
            ? "A reply is ready for Sarah to check."
            : "Waiting for the broker."),
      );
    if (!keys(v.questions).length && !v.review)
      for (const k of r.topics) add(data.questions[k], t.application);
    if (!v.review && s.city_differences.length)
      add(
        "Reconcile " + s.city_differences.join(", ") + " with the schedule.",
        scheduleKey(),
        t.application,
      );
    if (!report) add("Request readable claims history for both lines.");
    if (!v.review)
      add("Review the latest evidence before handing off the file.");
  } else if (/recommend|agent|superflow|findings/i.test(raw)) {
    resultTitle = "Agent findings";
    const ctx = intakeContext(),
      advice = reportFor(ctx);
    if (advice && !currentAdvice(ctx))
      resultTitle = "Earlier agent findings · Revision " + ctx.r.rev;
    if (!advice)
      add(
        "There is no verified agent report for this revision. Review the evidence and rule checks manually.",
      );
    else
      for (const item of advice.findings)
        add(
          label(item.owner_role) + " · " + item.next_step,
          ...item.source_ids,
        );
  } else if (topic === "schedule" || topic === "authority") {
    const diff = s.city_differences;
    add(
      `${approved ? "Verified total" : "Schedule subtotal"} of ${currency(amount)} across ${s.sites} ${s.sites === 1 ? "site" : "sites"} and ${s.buildings} ${s.buildings === 1 ? "building" : "buildings"}.`,
      scheduleKey(),
    );
    if (diff.length)
      add(
        `The application and schedule disagree on ${diff.join(", ")}. The subtotal cannot establish quote authority.`,
        t.application,
      );
    if (keys(t.schedules).length > 1)
      add(
        scheduleDescription(t),
        ...(schedulePair(t) ? [schedulePair(t).prior, schedulePair(t).latest] : orderedSources(t.schedules)),
      );
    if (topic === "authority") {
      rule("A1");
      rule("A2");
      const unresolved =
        s.missing_values.length ||
        diff.length ||
        (keys(t.schedules).length > 1 && !t.active_schedule_candidate);
      if (unresolved) {
        lines.unshift(
          "Quote authority is still open. Verify the full schedule first.",
        );
      } else {
        const limits = t.authority.limits_usd;
        const tier = amount > limits.senior ? 2 : amount > limits.underwriter ? 1 : 0;
        const route = [
          "the amount falls within the underwriter’s value band.",
          "the amount requires senior review.",
          "the amount requires chief underwriting review.",
        ][tier];
        lines.unshift(approved ? route[0].toUpperCase() + route.slice(1) : "If the value is confirmed, " + route);
        visual = authorityBands(tier, approved, limits);
      }
      add("Every appetite exception requires referral, regardless of value.");
      const causes = new Set();
      for (const issue of t.issues.filter(
        (i) => i.kind === "mandatory_referral",
      )) {
        if (!causes.has(issue.reason))
          add(issue.rule + " · " + label(issue.reason), issue.source);
        causes.add(issue.reason);
      }
      for (const [line, opt] of entries(r.options)) {
        const outstanding = [];
        for (const raw of opt.quote || []) {
          const ruleId = raw.split(":")[0];
          if (ruleId === "A1") continue;
          const why =
            ruleId === "D2"
              ? "Verify the property schedule"
              : ruleId === "F1" && raw.includes("Verify claims")
                ? "Check claims and open losses"
                : raw.replace(/^[A-Z]\d: /, "").split(" [")[0];
          if (!causes.has(why)) outstanding.push(why);
          causes.add(why);
        }
        if (outstanding.length)
          add(
            label(line) +
              " · " +
              outstanding.join(". ").replace(/\.$/, "") +
              ".",
          );
      }
    } else {
      rule("D2");
      const building = s.rows.reduce(
        (total, b) => total + Number(b.building_usd),
        0,
      );
      const contents = s.rows.reduce(
        (total, b) => total + Number(b.contents_usd),
        0,
      );
      if (!s.missing_values.length) visual = allocation(building, contents);
      else
        add(
          "Some values are missing. Check the schedule before using this subtotal.",
        );
      const cities = [...new Set(s.rows.map((b) => b.address))];
      visual +=
        '<details class="locationsList"><summary>Scheduled addresses · ' +
        cities.length +
        "</summary>" +
        each(cities, (a) => "<p>" + esc(a) + "</p>") +
        "</details>";
    }
  } else if (topic === "installer") {
    for (const e of [...emails].reverse()) {
      const text = e.text
        .split(/(?<=[.?])\s+/)
        .filter((z) => /install|fitting|contractor/i.test(z))
        .join(" ");
      if (text) add(text, e.id);
    }
    const form = docs().find((doc) => t.application.startsWith(doc.key));
    const passage = form?.evidence?.pages?.["1"]
      ?.split(/\r?\n/)
      .find((x) => /install|fitting/i.test(x));
    if (passage) add("Application · " + passage, t.application);
    if (v.review)
      add(
        "Last review · " + label(v.review.details.facts.installer),
        t.application,
      );
    if (v.questions.installer)
      add("Sarah still needs to verify the installer arrangement.");
    rule("G1");
  } else if (topic === "history") {
    if (report) {
      resultTitle = "Claims history";
      visual = reportDates(report);
      add(
        report.status === "period_covered"
          ? "The report covers the required five years. Check any open claims before relying on the totals."
          : reportNote(report),
        reportKey(),
      );
      if (report.periods?.length)
        add(
          "Coverage period · " +
            report.periods
              .map((pair) => pair.map(dateOnly).join(" to "))
              .join(", "),
        );
      const claims = t.claims.filter((c) =>
        c.source.startsWith(reportKey() + "-"),
      );
      const claimId = raw.match(/\b[A-Z]+-\d{3,}\b/i)?.[0].toUpperCase();
      const selected = claimId
        ? claims.filter((c) => c.claim.toUpperCase() === claimId)
        : claims;
      if (claimId && !selected.length)
        add(
          "I couldn’t verify claim " +
            claimId +
            " in this report. Check the original claims history.",
        );
      for (const c of selected)
        add(
          c.claim +
            " · " +
            c.status +
            " · " +
            currency(c.incurred) +
            " incurred, " +
            currency(c.outstanding) +
            " outstanding.",
          c.source,
        );

      if (!claimId && !claims.length)
        add(
          "No individual claim amounts were extracted. Check the original report before treating this as a loss-free period.",
        );
    } else {
      const damaged = docs().find(
        (d) => d.problem && d.filename === r.hints.damaged,
      );
      add(
        damaged
          ? damaged.filename +
              " is unreadable. The claim status is unconfirmed."
          : "There’s no readable claims report for this review.",
        damaged?.key,
      );
      if (v.questions.history)
        add(
          keys(r.answers.history || {}).length
            ? "Check the new report against the original request."
            : "A replacement has already been requested. Wait for " +
                r.contact +
                " to reply.",
        );
      else if (!r.complete)
        add("Request five years of claims history for both lines.");
    }
    rule("C1");
    rule("F1");
  } else if (topic === "limits") {
    for (const [k, x] of entries(t.limits_usd))
      add(label(k) + " · " + currency(x), t.application);
    rule("G2");
  } else if (topic === "request") {
    add(emails[0].text, emails[0].id);
    if (r.rev > 1) add("Latest message · " + current.text, current.id);
    add(
      r.answered
        ? "Morgan’s first response is recorded."
        : r.due
          ? "Requested timing · " + displayDue(r.due) + "."
          : "No specific deadline recorded.",
    );
  } else {
    const words =
      raw
        .toLowerCase()
        .match(/[a-z0-9]{3,}/g)
        ?.filter(
          (x) =>
            ![
              "what",
              "how",
              "the",
              "where",
              "has",
              "that",
              "with",
              "which",
              "can",
              "this",
              "for",
              "does",
              "and",
              "are",
              "why",
              "who",
              "from",
              "was",
              "have",
              "about",
              "there",
              "other",
              "one",
              "ones",
              "else",
              "those",
              "these",
              "them",
              "then",
              "more",
              "tell",
              "please",
            ].includes(x),
        ) || [];
    if (!words.length)
      return '<div class="result"><strong>Which detail do you mean?</strong><p>Please include a name, location or topic, like “Who hires the installer?”</p></div>';
    const corpus = emails.concat(
      docs().flatMap((d) =>
        entries(d.evidence?.pages || {}).map(([n, text]) => ({
          id: d.key + "-p" + n,
          text,
        })),
      ),
    );
    const matches = corpus
      .flatMap((item) =>
        item.text.split(/\r?\n/).map((text) => ({
          text,
          id: item.id,
          score: words.filter((w) => text.toLowerCase().includes(w)).length,
        })),
      )
      .filter((item) => item.score)
      .sort((a, b) => b.score - a.score);
    for (const m of matches.slice(0, 3)) add(m.text, m.id);
  }
  if (!lines.length) return noVerifiedAnswer();
  const evidence =
    each(
      lines,
      (line, i) => "<p>" + esc(line) + "</p>" + (i === 0 ? visual : ""),
    ) + each([...refs], findingLink);
  return (
    '<div class="result"><strong>' +
    esc(resultTitle) +
    "</strong>" +
    evidence +
    (clause.length
      ? '<details class="clauses"><summary>' +
        icon("BookOpen") +
        "Appetite guide · " +
        clause.map((c) => esc(c.split(" · ")[0])).join(", ") +
        "</summary>" +
        each(clause, (c) => "<p>" + esc(c) + "</p>") +
        '<a class="source" target="_blank" rel="noopener" href="' + guideUrl() + '">Open guide</a></details>'
      : "") +
    "</div>"
  );
}
const prompts = {
  next: "What should I check next?",
  file: "What did the broker request?",
  request: "What did the broker request?",
  schedule: "How is the total calculated?",
  authority: "Who can quote this file?",
  installer: "Who hires the installer?",
  history: "What does the claims history show?",
  limits: "Which limits were requested?",
};
