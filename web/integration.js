const noAgentCredits = "No credits available to run the agent.";
const suggestionTitle = {
  clarify: "Clarify with the broker",
  verify_evidence: "Check the evidence",
  seek_guidance: "Request guidance",
  track_reply: "Follow up on the request",
  review_response: "Check the broker’s reply",
  withhold: "Hold for review",
  consider_referral: "Review the referral grounds",
};
function reportFor(ctx) {
  const report = ctx.v.recommendation?.details;
  const handoff = report?.handoff;
  if (
    !handoff ||
    handoff.revision !== ctx.r.rev ||
    report.guide !== ctx.t.guide
  )
    return null;
  return handoff;
}
function roleFindings(ctx) {
  const handoff = reportFor(ctx);
  if (!handoff || actor === "alex" || ctx.r.complete || ctx.hasDecisions)
    return [];
  const target = actor === "sarah" ? "assistant" : "underwriter";
  return handoff.findings.filter((f) => f.owner_role === target);
}
function findingLink(key) {
  if (key.startsWith("delivery-"))
    return btn("thread", "Sent mail", "source", "Mail");
  if (key.startsWith("review-"))
    return btn("history", "Review history", "source", "Clock3");
  return cite(key);
}
function findingEvidence(f) {
  const refs = [...new Set(f.source_ids.map(findingLink).filter(Boolean))];
  return (
    '<div class="briefSources">' +
    refs.join("") +
    (f.rule_ids?.length
      ? '<a class="source" href="' + guideUrl() + '" target="_blank" rel="noopener">' +
        icon("BookOpen") +
        "Guide · " +
        esc(f.rule_ids.join(", ")) +
        "</a>"
      : "") +
    "</div>"
  );
}
function sentence(s) {
  return esc(s) + (/[.!?]”?$/.test(s.trim()) ? "" : ".");
}
function currentAdvice(ctx) {
  return ctx.v.recommendation?.sequence === ctx.v.snapshot.at(-1);
}
function reviewSummary(report) {
  if (report?.reason === "credits_exhausted") return noAgentCredits;
  const review = report?.independent_review;
  const round = review?.correction;
  if (round?.status === "review_unavailable")
    return "The correction check didn’t finish. The recommendation is withheld pending human review.";
  if (round?.status === "invalid_correction")
    return "The correction failed validation. Use the original documents to check the outstanding items.";
  const latest = round?.recheck?.reviews || review?.reviews || [];
  if (latest.some(r => r.verdict === "unsafe"))
    return "The evidence reviewer blocked a proposed action. No decision was made by the agent. Check the original documents before proceeding.";
  const supported = report?.supported_findings?.length;
  if (!supported) return reviewReason(report?.reason);
  const total = report.independent_review.reviews.filter(r => r.key.startsWith("finding-")).length;
  return `${supported} of ${total} findings passed verification. Review the original evidence before deciding.`;
}
function checkedFindings(report) {
  if (!report?.supported_findings?.length) return "";
  const pending = report.manual_checks?.length
    ? `<ul class="manualChecks">${each(report.manual_checks, reason => `<li>${sentence(reason)}</li>`)}</ul>`
    : "";
  return `${pending}<details class="findingDetail partialFindings"><summary>View supported findings${icon("ChevronDown")}</summary>
    ${each(report.supported_findings, f => `<section>
      <strong>${esc(f.next_step)}</strong><p>${esc(f.reason)}</p>${findingEvidence(f)}
    </section>`)}
  </details>`;
}
function preparedBrief(ctx, lead = false) {
  const relevant = roleFindings(ctx);
  if (!relevant.length) return "";
  const f = relevant.find((x) => x.suggestion === "clarify") || relevant[0];
  const detail = (x) =>
    "<strong>" +
    esc(suggestionTitle[x.suggestion]) +
    "</strong><p>" +
    sentence(x.next_step) +
    "</p><p>" +
    sentence(x.reason) +
    "</p>" +
    findingEvidence(x);
  if (!currentAdvice(ctx)) return "";
  const others = relevant.filter((x) => x !== f);
  const title =
    f.suggestion === "clarify"
      ? "Check with " + firstName()
      : suggestionTitle[f.suggestion];
  if (lead)
    return `<section class="agentFinding"><details class="findingDetail"><summary>Agent assessment${icon("ChevronDown")}</summary><strong>${esc(title)}</strong><p>${sentence(f.next_step)}</p><p>${sentence(f.reason)}</p>${findingEvidence(f)}${each(others, detail)}</details></section>`;
  const reason =
    '<details class="findingDetail"><summary>Why this matters' +
    icon("ChevronDown") +
    "</summary><p>" +
    sentence(f.reason) +
    "</p>" +
    each(others, detail) +
    "</details>";
  return (
    '<section class="agentFinding">' +
    "<h3>" +
    esc(title) +
    "</h3>" +
    '<p class="chatLead">' +
    sentence(f.next_step) +
    "</p>" +
    findingEvidence(f) +
    reason +
    "</section>"
  );
}
function changeNote(ctx) {
  const { t } = ctx, pair = schedulePair(t);
  if (!ctx.answered.includes("schedule") || !pair) return "";
  const {previous: old, current: s} = pair;
  const restored = old.city_differences.filter(
    (city) => !s.city_differences.includes(city),
  );
  const value = Number(s.subtotal_usd),
    limits = t.authority.limits_usd;
  const route =
    value > Number(limits.senior)
      ? "chief"
      : value > Number(limits.underwriter)
        ? "senior"
        : "";
  const note = restored.length
    ? restored.join(", ") + " now appears on the schedule. "
    : "";
  return (
    note +
    (route ? "If verified, this amount requires " + route + " review. " : "")
  );
}
