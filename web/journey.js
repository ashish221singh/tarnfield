// Match the review form, the handoff and the saved record on partial reviews.
function openEvidence(f) {
  return [
    !f.values_verified && "property values",
    !(f.property_loss_review && f.gl_loss_review) && "claims history",
    f.installer === "unknown" && "installation",
    f.industry === "unknown" && "business activity",
    vals(f.uses || {}).includes("unknown") && "building use",
  ].filter(Boolean);
}

// Underwriting options come from the server for this specific reviewer and revision.
function caseAdvice(ctx) {
  const { r, v, t, schedule, report, pending } = ctx,
    review = v.review?.details,
    f = review?.facts;
  const lines = entries(v.requests);
  const outstanding = lines.filter(([key]) => r.workflow.outstanding.includes(key));
  const missing = review ? openEvidence(f) : [];
  const gaps = new Intl.ListFormat("en").format(missing);
  const total = currency(schedule.subtotal_usd);
  const limit = currency(
    t.authority.limits_usd[actor === "riley" ? "senior" : "underwriter"],
  );
  const replyDue = ([line]) => r.workflow.replyDue.includes(line);
  const handoff = entries(v.referrals).filter(([key]) => !v.decisions[key]);
  const termsDue = lines.filter(([key]) => r.workflow.termsDue.includes(key));
  const terms = termsDue.length > 0;
  const termsScope = termsDue
    .map(([k]) => label(k).toLowerCase())
    .join(" and ");
  const advice = preparedBrief(ctx);
  const intro = (title, text = "") =>
    `<p class="briefTitle">${esc(title)}</p>${text ? `<p class="chatLead">${esc(text)}</p>` : ""}${advice}`;
  const row = (title, text, buttons = "") =>
    `<section class="decisionRow"><h3>${esc(title)}</h3>${text ? `<p>${esc(text)}</p>` : ""}${buttons ? `<div class="quickWork">${buttons}</div>` : ""}</section>`;
  const call = (buttons) =>
    buttons ? `<div class="quickWork">${buttons}</div>` : "";
  const history = btn("history", "Open history", "soft", "Clock3");
  const mail = btn("thread", "Open mail", "quiet", "Mail");
  const back = btn(
    "back",
    query.value.trim()
      ? "Back to results"
      : scope === "My work"
        ? "Back to my work"
        : "Back to submissions",
    "soft",
  );
  const logged = r.history.filter((h) => h.kind === "decision").reverse();
  const results = entries(v.decisions)
    .map(([key, d]) =>
      row(
        label(key) + " · " + label(d.details.action),
        who(d.actor) + " — " + d.details.reason,
      ),
    )
    .join("");
  if (actor === "alex") {
    const inspected = r.inspections || [];
    const pending = logged.filter(h => r.inspectionStatus.pending.includes(h.sequence));
    const last = inspected.at(-1);
    const finished = last && logged.find(h => h.sequence === last.decision);
    const status = r.inspectionStatus;
    const count = `${status.finished} of ${status.total} inspected`;
    const done = finished ? `<section class="inspectionDone" tabindex="-1">
      <h3>${icon("Check")}${status.done ? "Inspection complete" : count}</h3>
      <p>${inspectionMessage(finished)} The decision is unchanged.</p>
      <p>${status.done ? "All recorded decisions are inspected. You can find this submission in My work under Completed." : "Next step · " + esc(r.action)}</p>
      ${!pending.length ? call(back) : ""}
    </section>` : "";
    return (done || intro(logged.length ? (logged.length === 1 ? "Inspect the underwriting decision" : "Inspect " + logged.length + " decision records") : "No underwriting decision has been recorded yet.",
      logged.length ? "Check the rationale, broker replies and evidence available when the decision was made." : "History shows the submission and all reviews so far.")) +
      each([...pending, ...logged.filter(h=>!pending.includes(h))],h=>row(label(h.details.line) + " · " + label(h.details.action) +
        (h.details.recipient ? " to " + first(h.details.recipient) : ""),
        who(h.actor) + " — " + h.details.reason,
        btn("audit:" + h.sequence,pending.includes(h) ? "Inspect decision" : "View inspected decision",
          h === pending[0] ? "primary" : "soft","FileText"))) + call(history + mail);
  }
  if (r.complete || (terms && !outstanding.length && !lines.some(replyDue))) {
    return (
      intro(
        terms ? "Terms still due" : "Review complete",
        terms
          ? "Morgan sent the decision notice. Pricing and terms for " +
              termsScope +
              " are still due in the policy system."
          : "The decision is recorded and Morgan sent the reply to " +
              firstName() +
              ".",
      ) +
      results +
      call(back + history + mail)
    );
  }
  if (actor === "sarah" && pending.length && (!review || ctx.answered.length)) {
    const result = intakeOutcome(ctx);
    return intro(result.title, result.lead) + result.body + call(result.cta);
  }
  const partly = missing.length || pending.length;
  const problem = missing.length ? "Confirm " + gaps + " before quoting." : "";
  const proof = !review
    ? ""
    : `<section class="evidenceStrip">
 <div><strong>${esc(who(v.review.actor))}’s review</strong>${btn("reviewRecord", "Review details", "quiet", "ClipboardList")}</div>
 <p class="handoffNote">${esc(review.reason)}</p>
 <div>${btn("source:" + f.schedule, total + " · " + (f.values_verified ? "Values checked" : "Verify values"), "evidenceLink", "Sheet")}
 ${btn(f.report ? "source:" + f.report : "documents", f.property_loss_review && f.gl_loss_review ? "Claims checked" : report ? "Check claims" : "Claims missing", "evidenceLink", "FileText")}</div></section>`;
  const waiting = pending.length
    ? "Waiting for " +
      firstName() +
      " to confirm " +
      pending.map((k) => label(k).toLowerCase()).join(" and ") +
      "."
    : "";
  const updates = handoff
    .map(([key, h]) =>
      row(
        label(key) +
          " · " +
          (h.accepted ? "Accepted by " : "Referred to ") +
          who(h.details.recipient),
        h.details.reason,
      ),
    )
    .join("");
  if (actor === "sarah") {
    const owner = handoff[0]?.[1].details.recipient || "morgan";
    return (
      intro(
        outstanding.length
          ? "Your " +
              (partly ? "partial " : "") +
              "review is with " +
              first(owner) +
              "."
          : "Underwriting has recorded a decision.",
        waiting ||
          (problem
            ? "Underwriting still needs to confirm " + gaps + "."
            : "") ||
          (outstanding.length
            ? "You’re done for now. If the broker sends new evidence, the file will return to My work."
            : "Morgan handles the broker response."),
      ) +
      proof +
      results +
      call(
        (!r.todo.sarah ? back : "") +
          (!keys(v.decisions).length
            ? btn(
                "review",
                missing.length ? "Finish checks" : "Update review",
                "soft",
              ) + (pending.length ? mail : btn("ask", "Ask broker", "quiet"))
            : history + mail),
      )
    );
  }
  const inbound = handoff.filter(([, h]) => h.details.recipient === actor);
  if (actor !== "morgan" && !inbound.length && !keys(v.decisions).length) {
    return (
      intro(
        "There’s no referral assigned to you.",
        waiting || "You can still review the documents and history.",
      ) + call(history)
    );
  }
  const accept = inbound.filter(([, h]) => !h.accepted);
  if (accept.length)
    return (
      intro(
        "You have a referral from " + who(accept[0][1].actor) + ".",
        waiting ||
          "Accept the referral to take responsibility for the review. Morgan will reply to the broker.",
      ) +
      each(accept, ([key, h], i) =>
        row(
          label(key),
          h.details.reason,
          btn("accept:" + key, "Review referral", i ? "soft" : "primary"),
        ),
      ) +
      proof
    );
  if (actor === "jamie" && inbound.length)
    return (
      intro(
        "You accepted the referral for chief review.",
        "Your handoff is complete. Chief review continues outside this workspace. Morgan still owes the broker a reply.",
      ) +
      updates +
      proof +
      call(history + back)
    );
  if (!review && !keys(v.decisions).length)
    return (
      intro("The evidence still needs review.", waiting || requestSummary(r)) +
      `<div class="chatChecks">${guidance()}</div>` +
      call(
        (actor === "morgan"
          ? btn("review", "Review evidence", "primary")
          : "") + mail,
      )
    );
  const needsSplit = r.workflow.needsSplit;
  if (actor === "morgan" && needsSplit && !r.splitInstruction)
    return intro("Separate handling needs broker permission",
      "The current emails don’t establish permission. Check the correspondence and review the coverage scope before proceeding.") +
      call(btn("review", "Review coverage", "primary") + mail) + proof;
  if (actor === "morgan" && needsSplit)
    return (
      intro(
        "Can these coverages be handled separately?",
        "Check the broker’s instructions and record the basis for allowing separate decisions.",
      ) +
      call(btn("split", "Review permission", "primary") + mail) +
      proof
    );
  const own = entries(r.options);
  const due = lines.filter(replyDue);
  const mustReply = due.some(([k]) => v.decisions[k]);
  const canEdit = review && !keys(v.decisions).length && own.length;
  const incomplete =
    canEdit &&
    missing.length &&
    own.some(([, o]) => o.quote?.length && !o.decline) &&
    !pending.length &&
    !mustReply;
  const openChecks = incomplete ? problem : "";
  const single =
    own.length === 1 &&
    own[0][0] === "package" &&
    !mustReply &&
    !openChecks &&
    !waiting;
  const option = own[0]?.[1];
  const above = single && option.quote.some((error) => error.startsWith("A1:"));
  const recipient =
    above &&
    (option.riley?.length === 0
      ? "Riley"
      : option.jamie?.length === 0
        ? "Jamie"
        : "");
  const reasonForReview = above
    ? total + " exceeds your " + limit + " quote limit."
    : option?.decline?.length === 0
      ? "You can review a decline under the liability exception."
      : option?.quote?.length
        ? "Resolve the outstanding checks or refer the case."
        : "The file is within your quote authority.";
  let lead =
    actor === "morgan" && mustReply
      ? "The decision is ready to share with " + firstName() + "."
      : own.length
        ? openChecks ||
          waiting ||
          (own.length > 1
            ? "Review each coverage separately."
            : reasonForReview)
        : mustReply
          ? "Morgan will send the decision to " + firstName() + "."
          : handoff.length
            ? first(handoff[0][1].details.recipient) +
              (handoff[0][1].accepted
                ? " accepted the referral."
                : " needs to accept the referral.") +
              (actor === "morgan" ? " You’ll send the broker’s reply." : "")
            : "No further action is assigned to you.";
  const firstAction = own.find(([, o]) =>
    vals(o).some((errors) => !errors.length),
  )?.[0];
  const quoteActions = each(own, ([line, o]) => {
    const options = entries(o).filter(([, errors]) => !errors.length);
    const distinct = new Set();
    for (const raw of o.quote) {
      const rule = raw.split(":")[0];
      if (above && rule === "A1") continue;
      if (
        (rule === "D2" && !f?.values_verified) ||
        (rule === "F1" &&
          missing.includes("claims history") &&
          raw.includes("Verify claims")) ||
        raw.startsWith("Verify outstanding")
      )
        continue;
      const cause =
        rule === "A1"
          ? total +
            " exceeds your " +
            currency(
              t.authority.limits_usd[
                actor === "riley" ? "senior" : "underwriter"
              ],
            ) +
            " limit."
          : rule === "D2"
            ? "The total insured value is unresolved."
            : raw
                .replace(/^[A-Z]\d: /, "")
                .replace(/ \[.*\]$/, "")
                .replace(/[.]?$/, ".");
      distinct.add(cause.charAt(0).toUpperCase() + cause.slice(1));
    }
    const reason = [...distinct].join(" ");
    const titles = {
      quote: "Review quote decision",
      riley: "Refer to Riley",
      jamie: "Refer to Jamie",
      decline: "Review decline",
    };
    const preferred =
      options.find(([k]) => k === "quote") ||
      options.find(([k]) => k === "decline") ||
      options[0];
    const buttons = each(options, ([key]) =>
      btn(
        "decision:" + line + ":" + key,
        titles[key],
        key !== preferred?.[0] ||
          line !== firstAction ||
          incomplete ||
          mustReply
          ? "soft"
          : "primary",
      ),
    );
    if (single && line === "package")
      return (
        `<p class="chatLead">${esc([recipient ? recipient + " can take the referral. " + (actor === "morgan" ? "You’ll still reply to " + firstName() + "." : "Morgan will reply to " + firstName() + ".") : "", reason, !o.quote.length ? "Decide whether to offer terms. Pricing and binding stay in the policy system." : ""].filter(Boolean).join(" "))}</p>` +
        call(buttons)
      );
    if (openChecks && !reason) return buttons ? call(buttons) : "";
    return row(
      label(line) +
        (o.quote.length ? " · Quote unavailable" : " · Within authority"),
      reason ||
        (o.quote.length
          ? !waiting && !openChecks
            ? problem
            : ""
          : "Pricing and binding happen in the policy system."),
      buttons,
    );
  });
  const priorityReply =
    due.find(([k]) => v.decisions[k])?.[0] || (!own.length && due[0]?.[0]);
  const replies =
    actor === "morgan"
      ? each(due, ([key]) => {
          const notice = !!v.decisions[key];
          return row(
            key === "package"
              ? notice
                ? "Reply to " + firstName()
                : "Optional reply to " + firstName()
              : label(key) +
                  (notice ? " · Decision notice" : " · Indication of interest"),
            notice
              ? "Preview the wording before it goes to the broker."
              : "You can confirm interest while the underwriting decision is pending.",
            btn(
              "respond:" + key,
              notice ? "Preview decision email" : "Preview interest email",
              key === priorityReply ? "primary" : "soft",
              "Mail",
            ),
          );
        })
      : "";
  if (openChecks) {
    return (
      intro(
        lead,
        "The schedule lists " +
          total +
          " across " +
          schedule.sites +
          (schedule.sites === 1 ? " site." : " sites.") +
          " Check the evidence before choosing a reviewer.",
      ) +
      proof +
      call(btn("review", "Finish evidence review", "primary")) +
      replies +
      (quoteActions
        ? `<details class="otherWork"><summary>Referral options${icon("ChevronDown")}</summary>${quoteActions}</details>`
        : "")
    );
  }
  return (
    intro(lead) +
    results +
    (mustReply ? replies : "") +
    quoteActions +
    (own.length && inbound.length
      ? each(inbound, ([line, h]) =>
          row("Referred by " + who(h.actor), h.details.reason),
        )
      : updates) +
    (!mustReply ? replies : "") +
    proof +
    ((!own.length && !due.length && !r.todo[actor]) ||
    (actor === "riley" && mustReply && !own.length)
      ? call(back)
      : "") +
    (canEdit && !incomplete
      ? call(btn("review", "Update evidence", "quiet"))
      : "")
  );
}
