function reviewedFacts() {
  const r = record,
    v = r.state,
    d = v.review?.details;
  if (!d) return "";
  const f = d.facts;
  const items = [
    [
      "Request",
      entries(f.requests)
        .map(([k, a]) => label(k) + " · " + label(a))
        .join(" / "),
    ],
    ["Business", label(f.industry)],
    [
      "Installer",
      {
        customer: "Customer hires directly",
        applicant: "Applicant installs",
        subcontract: "Applicant hires a subcontractor",
        none: "No installation",
        unknown: "Unconfirmed",
      }[f.installer],
    ],
    [
      "Building use",
      [...new Set(vals(f.uses || {}))]
        .map((u) => (u === "unknown" ? "Unconfirmed" : label(u)))
        .join(", "),
    ],
    ["Values", f.values_verified ? "Checked" : "Unverified"],
    [
      "Claims",
      f.property_loss_review && f.gl_loss_review
        ? "Both lines reviewed"
        : "Review outstanding",
    ],
  ];
  return `<section class="reviewed"><div class="between"><h2>${keys(v.questions).length || openEvidence(f).length ? "Partial review" : "Review"} from ${who(v.review.actor)}</h2><small>Revision ${r.rev}</small></div><p class="reviewMemo">${esc(d.reason)}</p><dl>${each(items, ([k, val]) => `<div><dt>${k}</dt><dd>${esc(val)}</dd></div>`)}</dl>
 <h3>Sources reviewed</h3><div class="sourceGroup">${each(d.sources, cite)}</div></section>`;
}
function brokerProgress() {
  const r = record,
    v = r.state;
  const checked = r.history.filter(
    (h) => h.kind === "answer_verified" && !v.questions[h.details.topic],
  );
  const open = keys(v.questions);
  if (!checked.length && !open.length) return "";
  const canCheck = (k) => keys(r.answers[k]).length;
  return `<section class="replyStatus"><div class="between"><h2>Broker questions</h2>${btn("thread", "Open emails", "source", "Mail")}</div>
 ${each(open, (k) => `<div class="topic"><div><strong>${label(k)}</strong><small>${canCheck(k) ? "Reply received · Sarah to verify" : "Waiting for " + esc(r.contact)}</small></div>${actor === "sarah" && canCheck(k) ? (k === "history" && r.replacement ? btn("replace", "Review replacement", "soft") : btn("resolve:" + k, "Verify answer", "soft")) : ""}</div>`)}
 ${each(checked, (h) => `<div class="topic"><div><strong class="line">${icon("Check")}${label(h.details.topic)}</strong><small>${esc(h.details.reason)}</small></div>${cite(h.details.source)}</div>`)}
 </section>`;
}
