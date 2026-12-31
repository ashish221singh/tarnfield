// Dispatch by the task, not by the name of a model. The desk owns facts and actions.
function draftRequest(q) {
  return (
    /^(?:draft|compose|write|prepare|send)\b.{0,60}\b(?:email|message|reply|letter|broker|response)\b/i.test(
      q,
    ) ||
    /^(?:(?:please|can you|could you) )?(?:email|contact|ask|reply to) (?:the )?(?:broker)\b/i.test(
      q,
    )
  );
}
// Intent selects a view or a review form. No text from a model is an instruction.
function mentionsSite(q) {
  return record?.checks?.requested_cities?.some(
    (city) => city && q.toLowerCase().includes(city.toLowerCase()),
  );
}
function cleanIntent(q) {
  return q
    .toLowerCase()
    .replace(/\b[\p{L}'-]+\b/gu, (word) =>
      word === record?.contact?.split(" ")[0].toLowerCase() ? "broker" : word,
    )
    .replaceAll("’", "'")
    .replace(/\s+/g, " ")
    .trim()
    .replace(
      /^(?:(?:hey|hi|please|actually|sorry|no|nope|i (?:was |am )?(?:mean|meant|asked|asking)(?: about)?|i'm asking|(?:can|could|would) you(?: please)?|help me|tell me|show me|i (?:need|want) to)\b[ ,:-]*)+/,
      "",
    )
    .replace(/[.?!]+$/, "");
}
function nextStepRequest(q) {
  const text = cleanIntent(q);
  if (
    /\b(?:if|about the|mean|recommend for|different|compare|in general)\b/.test(
      text,
    )
  )
    return false;
  return [
    /^what (?:(?:should|can|do|must|shall) (?:i|we|you) (?:need to |have to )?|to )(?:check next|do|work on|take care of)\b/,
    /^how (?:do i|can i|should i|can we|do we|to) (?:proceed|move (?:this |it )?(?:ahead|forward)|finish|complete|handle this)\b/,
    /^what(?:'s| is| are) (?:my |our |the )?(?:next|left to do|pending|outstanding|still open|task)\b/,
    /^(?:what (?:happens|comes) next|what now|next(?: steps?| actions?)?|what needs (?:my )?attention|anything (?:else|left)|what do you need from me)\b/,
    /^(?:(?:am i|are we) (?:done|finished)|is (?:this|it|my work|this case) (?:done|closed|complete))\b/,
  ].some((test) => test.test(text));
}
function sourceRequest(text) {
  const item = text
    .replace(
      /^(?:open|show|find|locate|take me to|bring up|view|go to|where (?:can i find|is|are|do i find)|where's|where|list|see|read|pull up|display) /,
      "",
    )
    .replace(
      /^(?:(?:the|my|our|this|latest|original|updated|revised|first|all|case|broker's|submission) )+/,
      "",
    )
    .replace(
      / (?:here|please|in (?:this|the) (?:case|file|submission|app)|located)$/,
      "",
    );
  return /^(?:documents?|attachments?|sources?|application|spreadsheet|(?:property |location )?schedule(?: of values)?|claims? report|loss (?:runs?|report|history)|[\w.-]+\.(?:pdf|xlsx)|(?:broker )?(?:emails?|mail|thread|inbox)|details(?: & history)?|(?:agent |file )?analysis|(?:appetite )?guide|review details)$/.test(
    item,
  );
}
function caseRoute(q) {
  const text = cleanIntent(q);
  if (sourceRequest(text)) return "source";
  if (
    /^(?:why (?:can'?t|cannot) (?:i|we) (?:quote|approve)|what (?:is|are) (?:the )?(?:blockers?|blocking the quote)|why (?:is|was) (?:a |the )?(?:quote|approval) (?:blocked|unavailable))\b/.test(
      text,
    )
  )
    return "blockers";
  if (
    [
      /^(?:open |show |view |inspect |check |trace |list |the |all |our |past |previous |case |submission |file |agent |decision |review |audit )*(?:history|log|trail|runs?|decisions?|timeline|events?)(?: for (?:this|the) (?:case|file|submission))?$/,
      /^what (?:happened|have we done|has happened|(?:was|were) (?:the |our )?(?:last |previous )?(?:decisions?|outcome))\b/,
      /^(?:who|when|why|what) (?:did )?(?:was |were |has |have )?(?:this |it |the case |we |i |they |sarah |morgan |riley |jamie )?(?:decide|approv|declin|referred|refer |accept|reviewed|verified|sent|send |quote)(?!.*\b(?:broker)\b)/,
      /^(?:why (?:was |did ).*(?:declined|referred|approved|quoted)|what did (?:sarah|morgan|riley|jamie) (?:do|check|review))\b/,
    ].some((test) => test.test(text))
  )
    return "caseHistory";
  if (
    [
      /^where(?:'s| is| are)? (?:my |the |this |our )?(?:case|file|submission|it|we)(?: is| at| now| currently| right now| located| sitting| standing| in (?:the |this )?(?:app|queue|workflow|process))*$/,
      /^(?:what(?:'s| is) )?(?:case |submission |file |current |my |this |the )*(?:status|stage|progress|owner|assignee)(?: (?:of|for|on) (?:this|the)(?: case| file| submission)?)?(?: right now| now)?$/,
      /^who(?:'s| is)? (?:owns?|has|responsible|handling|working on|looking at|in charge|assigned|reviewing|up next|goes next|acts next|handles this|needs to act|are we waiting (?:on|for))\b(?!.*\b(?:claim|warehouse|building|property|site|contract|installation|installer|policy|business|coverage)\b)/,
      /^who(?:'s| is) (?:this |the |our )?(?:file |submission |case )?(?:owner|underwriter|reviewer|assignee|assigned to|with)$/,
      /^(?:where (?:do we|does (?:this|it|this case)) stand|what stage (?:is|are)|why (?:is|are) (?:it|this|we|this case|this file|this submission) (?:still )?(?:pending|blocked|waiting|stuck|on hold|here|in my work)|what(?:'s| is) (?:holding|blocking|stopping) (?:us|this|me|the case|it))\b/,
    ].some((test) => test.test(text))
  )
    return "status";
  if (nextStepRequest(text)) return "next";
  if (
    /^(?:preview|open|draft|write|compose|prepare|send|review|respond|email|reply)\b.*\b(?:notice|interest email|decision email|decision to|outcome|notification)\b/.test(
      text,
    )
  )
    return "notice";
  if (
    /^(?:send|pass|hand) (?:it |this |this (?:case|submission) )?(?:over )?to (?:morgan|riley|jamie|underwriting)\b/.test(
      text,
    )
  )
    return "action";
  if (
    draftRequest(text) ||
    /^(?:ask for|request|draft|reply|respond|send (?:it|this|a reply)|follow up with)\b/.test(
      text,
    )
  )
    return "draft";
  const command = text.replace(
    /^(?:(?:start|open|prepare|begin|record|proceed with|make|check|the|a|my|return to) )+/,
    "",
  );
  if (
    /^(?:approve|approval|quote|decline|reject|escalate|refer(?:ral)?|accept|split|separate|verify|evidence|hand ?off|handover|hand (?:it|this) over|pass (?:it|this) (?:on|to)|send (?:it |this )?to (?:morgan|riley|jamie|underwriting)|review|decision)\b/.test(
      command,
    )
  )
    return "action";
  return "";
}
function agentRoute(q) {
  if (record?.sourceReview) return "reasoning";
  const text = q.trim().toLowerCase();
  const task = caseRoute(text);
  if (task) return task;
  if (
    /^(what did|what does|when did|who sent|show|read|which)\b.*\b(broker|email)\b/.test(
      text,
    ) &&
    !/imply|impact|mean|disagree|suggest/.test(text)
  )
    return "request";

  if (
    /\b(who (?:can|may|should|must) (?:quote|refer|approve|sign off)|authority|authorized|authorised|can (?:we|i|morgan|riley) (?:quote|approve|bind|decline)|referral (?:rules?|thresholds?|limits?))\b/.test(
      text,
    )
  )
    return "authority";
  if (
    /^(?:please )?(?:bind|quote|approve|decline|refer|issue|send|delete|change|update|record|accept)\b/.test(
      text,
    )
  )
    return "action";
  if (
    Object.values(prompts).includes(q) ||
    /^(what (?:should i check next|is next|do i do|needs attention)|what.s (?:missing|next|left)|next step)\b/.test(
      text,
    )
  )
    return "facts";
  if (
    /\b(implications?|imply|implies|impact|interpret|interpretation|suggest|strateg\w*|weigh|tradeoffs?|summari[sz]e|synthesis|prioriti[sz]e|affect|explain|consequences?|mean for|mean to|think|red flags?|risks?|propose|would|should|disagree|alternatives?|compare|how does|why does|what if|what else|follow.up)\b/.test(
      text,
    ) ||
    /^(?:and|but|what about|why\??$|tell me more|which is|how about)\b/.test(
      text,
    )
  )
    return "reasoning";
  if (
    /\b(changed|changes|new reply|since|updated|revised|difference between revisions)\b/.test(
      text,
    )
  )
    return "changes";
  if (
    /\b(tiv|insured value|total|subtotal|values?|calculation|calculated)\b/.test(
      text,
    ) &&
    !/\b(claims?|loss|limits?|premium)\b/.test(text)
  )
    return "schedule";
  if (
    /\b(open claims?|loss history|claims? history|loss runs?|claims? report|report date|claims?|installer|installation|locations?|schedule|sites?|warehouses?|buildings?|limits?|deadline|due|agent findings|broker request)\b/.test(
      text,
    ) ||
    mentionsSite(text) ||
    /what did .* (ask|request)|when .*reply/.test(text)
  )
    return "facts";
  return "reasoning";
}

// Context for short follow-ups stays within this reviewer’s current case snapshot.
function turnIntent(t) {
  if (record?.sourceReview) return { q: t.q, route: "reasoning" };
  const text = cleanIntent(t.q);
  const prior = deskChat.turns
    .slice(0, deskChat.turns.indexOf(t))
    .findLast((x) => !x.error);
  if (
    prior &&
    /^(?:only |just |about |only about |just about |for )?(?:the )?(?:installer|installation|schedule|locations?|claims?|loss history|limits?|building details)(?: only| instead)?$/.test(
      text,
    ) &&
    (prior.route || agentRoute(prior.q)) === "draft"
  )
    return { q: text, route: "draft" };
  if (
    prior &&
    /^(?:go ahead|do (?:it|that)|let's do (?:it|that)|yes|why|how|what about now|and now)$/.test(
      text,
    )
  ) {
    const route = prior.route || agentRoute(prior.q);
    if (
      [
        "next",
        "status",
        "action",
        "notice",
        "draft",
        "source",
        "caseHistory",
      ].includes(route)
    )
      return { q: prior.q, route };
  }
  return { q: t.q, route: t.route || agentRoute(t.q) };
}

function sourceAnswer(q, answer) {
  const text = cleanIntent(q);
  const links = (msg, controls) =>
    (answer || "<p>" + esc(msg) + "</p>") +
    '<div class="chatLinks">' +
    controls +
    "</div>";
  if (/\b(?:mail|emails?|thread|inbox)\b/.test(text))
    return links(
      "The conversation with " + record.contact + " is in Mail.",
      btn("thread", "Open broker mail", "soft", "Mail"),
    );
  if (/\bguide\b/.test(text))
    return links(
      "The appetite guide sets out the review rules.",
      '<a class="source" href="' + guideUrl() + '" target="_blank" rel="noopener">Open appetite guide</a>',
    );
  if (/\banalysis\b/.test(text))
    return links(
      "Review the evidence checks for revision " + record.rev + ".",
      btn("panelAnalysis", "Open analysis", "soft"),
    );
  if (/\breview details\b/.test(text) && record.state.review)
    return links(
      "The current review was recorded by " +
        who(record.state.review.actor) +
        ".",
      btn("reviewRecord", "Review details", "soft"),
    );
  const named = text.match(/[\w.-]+\.(?:xlsx|pdf)\b/)?.[0];
  const wanted = /\b(?:schedule|spreadsheet)\b/.test(text)
    ? scheduleKey()
    : /\b(?:claims?|loss)\b/.test(text)
      ? reportKey()
      : /\bapplication\b/.test(text)
        ? record.checks.application
        : null;
  const candidates = docs()
    .filter((d) =>
      named ? d.filename.toLowerCase() === named : wanted?.startsWith(d.key),
    )
    .reverse();
  if (candidates.length) {
    if (
      answer &&
      candidates.every((d) => answer.includes('data-do="source:' + d.key))
    )
      return answer;
    const selected = /\b(original|first)\b/.test(text)
      ? candidates.slice(-1)
      : /\b(latest|updated|revised)\b/.test(text)
        ? candidates.slice(0, 1)
        : candidates;
    return links(
      selected.length > 1
        ? "I found more than one revision. The latest is first."
        : "You’ll find it in Sources under revision " + selected[0].rev + ".",
      each(selected, (d) => cite(d.key)),
    );
  }
  return links(
    named
      ? "I couldn’t find " + named + " in this submission."
      : "Open Sources to see the original attachments for this submission.",
    btn("documents", "Open sources", "soft", "Files"),
  );
}
function historyAnswer(q, answer) {
  const text = cleanIntent(q);
  const kind = /\b(?:runs?|agent|analysis)\b/.test(text)
    ? ["agent_report"]
    : /\b(?:mail|sent|send|reply|respond)\b/.test(text)
      ? ["questions_sent", "broker_answer"]
      : /\b(?:decision\w*|decide\w*|refer\w*|declin\w*|approv\w*|quote\w*)\b/.test(
            text,
          )
        ? ["decision"]
        : null;
  const by = text.match(/\b(sarah|morgan|riley|jamie)\b/)?.[1];
  const events = record.history
    .filter(
      (h) =>
        (!kind || kind.includes(h.kind)) &&
        (!by || by === h.actor || by === h.details.recipient),
    )
    .reverse();
  const audit = actor !== "sarah" && events.find((h) => h.kind === "decision");
  const controls =
    '<div class="chatLinks">' +
    (audit ? btn("audit:" + audit.sequence, "Inspect decision", "soft") : "") +
    btn("history", "Open history", "soft", "Clock3") +
    "</div>";
  if (answer) return answer + controls;
  if (!events.length)
    return (
      "<p>I don’t see that event in the submission history.</p>" + controls
    );
  return (
    '<ol class="chatTimeline">' +
    each(events.slice(0, 4), (h) => {
      const d = h.details;
      const what =
        {
          decision:
            label(d.line) +
            " · " +
            label(d.action) +
            (d.recipient ? " to " + who(d.recipient) : ""),
          review: "Evidence reviewed",
          received: h.revision === 1 ? "Submission received" : "Broker replied",
          reply: "Broker replied",
          agent_report: d.handoff
            ? "Analysis verified"
            : "Manual review required",
          questions_sent:
            "Asked about " + (d.topics || []).map(label).join(", "),
          broker_answer: "Sent broker response",
          handoff_accepted: "Referral accepted",
          answer_verified: label(d.topic) + " verified",
          split_approved: "Separate handling approved",
        }[h.kind] || label(h.kind);
      return (
        "<li><small>Rev " +
        esc(h.revision) +
        " · " +
        esc(who(h.actor)) +
        "</small><strong>" +
        esc(what) +
        "</strong>" +
        (d.reason ? "<p>" + esc(d.reason) + "</p>" : "") +
        "</li>"
      );
    }) +
    "</ol>" +
    controls
  );
}

// Reuse the case brief’s enabled actions so chat cannot offer a form that the
// reviewer can’t open. Only a human can submit the form, with server validation.
function chatControls(q, route) {
  const text = cleanIntent(q);
  const controls = Array.from(
    document.querySelectorAll(".startBrief .quickWork button[data-do]:enabled"),
  );
  const property = /\bproperty\b/.test(text),
    gl = /\b(gl|general liability|liability)\b/.test(text);
  const line = property === gl ? null : property ? "property" : "gl";
  let wanted;
  if (route === "notice") wanted = /^respond:/;
  if (route === "action") {
    if (/\b(?:accept|take ownership)\b/.test(text)) wanted = /^accept:/;
    else if (/\b(?:split|separate)\b/.test(text)) wanted = /^split$/;
    else if (
      /\b(?:hand ?off|hand (?:it|this) over|handover|morgan|underwriting|pass)\b/.test(
        text,
      )
    )
      wanted = /^review$/;
    else if (/\b(?:refer|referral|escalate|riley|jamie)\b/.test(text))
      wanted = /riley/.test(text)
        ? /^decision:\w+:riley$/
        : /jamie/.test(text)
          ? /^decision:\w+:jamie$/
          : /^(?:decision:\w+:(?:riley|jamie)|accept:\w+)$/;
    else if (/\b(?:approve|quote|approval)\b/.test(text))
      wanted = /^decision:\w+:quote$/;
    else if (/\b(?:reject|decline)\b/.test(text))
      wanted = /^decision:\w+:decline$/;
    else if (/\bdecision\b/.test(text)) wanted = /^decision:/;
    else if (/\b(?:verify|review|evidence|check)\b/.test(text))
      wanted = /^(?:resolve:|replace$|review$)/;
  }
  if (wanted && /^verify\b/.test(text)) {
    if (/\b(?:installer|installation)\b/.test(text))
      wanted = /^resolve:installer$/;
    else if (/\b(?:revised schedule|replacement schedule)\b/.test(text))
      wanted = /^resolve:schedule$/;
    else if (/\b(?:replacement|new|updated)\b/.test(text))
      wanted = /^(?:resolve:history|replace)$/;
  }
  const available = controls.filter((b) => {
    const code = b.dataset.do;
    if (
      line &&
      /^(?:accept|decision|respond):/.test(code) &&
      code.split(":")[1] !== line
    )
      return false;
    return wanted?.test(code);
  });
  const preferred = controls.find((b) => b.classList.contains("primary"));
  // A decline request must never open a quote form (or vice versa).
  if (!available.length && ["notice", "action"].includes(route))
    return {
      html: btn(
        route === "notice" ? "thread" : "history",
        route === "notice" ? "Open mail" : "Open history",
        "soft",
      ),
      available: false,
    };
  const chosen = available.length ? available : preferred ? [preferred] : [];
  const html = each(chosen, (b) => {
    const [action, key] = b.dataset.do.split(":");
    const scoped =
      ["decision", "accept", "respond"].includes(action) && key !== "package";
    return btn(
      b.dataset.do,
      b.textContent.trim() + (scoped ? " · " + label(key) : ""),
      "soft",
    );
  });
  const code = chosen[0]?.dataset.do.split(":")[0];
  const prompts = {
    review:
      "Check the proposed details against the evidence. Save only what you’ve verified.",
    resolve:
      "Check the broker’s reply and record why it resolves the question.",
    replace:
      "Check that the replacement covers the right applicant and both lines.",
    respond:
      "Check the wording for " + record.contact + " before sending the reply.",
    accept:
      "Review the referral reason before accepting responsibility for this file.",
    split: "Check the broker’s instructions before separating the two lines.",
    decision:
      "Review the evidence and record your rationale. The decision stays open until you confirm.",
  };
  return {
    html: html || btn("history", "Open history", "soft", "Clock3"),
    available: available.length > 0,
    prompt: prompts[code],
  };
}
function caseStatus(q) {
  const ctx = intakeContext(),
    { r, v, topics, pending, answered } = ctx;
  if (actor === "alex" && r.inspectionStatus?.done)
    return "<p>You’ve inspected every decision in this submission. No further inspection is due.</p>";
  const brief = $(".startBrief"),
    lines = [];
  if (
    caseRoute(q) === "status" ||
    (!r.todo[actor] && !r.waiting[actor] && !r.complete && !v.review)
  ) {
    const where = r.todo[actor]
      ? "My work › " + (actor === "alex" ? "Decision records" : "Needs action")
      : r.waiting[actor]
        ? "My work › Waiting"
        : "Shared submissions";
    lines.push(r.id + " is in " + where + " (revision " + r.rev + ").");
    const assigned = entries(r.todo).filter(([key]) => key !== "alex");
    if (assigned.length)
      lines.push(
        assigned.map(([key, task]) => who(key) + " · " + task).join("\n"),
      );
    if (/\b(?:underwriter|owner|owns|responsible)\b/.test(cleanIntent(q)))
      lines.push(who(v.broker_owner) + " owns the broker response.");
  }
  if (isIntake(ctx) && topics.length && !pending.length && r.rev === 1) {
    const list = new Intl.ListFormat("en").format(
      topics.map((k) => label(k).toLowerCase()),
    );
    lines.push(
      "Ask " +
        r.contact +
        " to clarify " +
        list +
        ". Check the draft before sending it, then verify the reply against the documents.",
    );
  } else {
    const intake = isIntake(ctx) ? intakeOutcome(ctx) : null;
    const lead =
      intake?.title || brief.querySelector(":scope > .briefTitle")?.textContent;
    const detail =
      intake?.lead || brief.querySelector(":scope > .chatLead")?.textContent;
    if (lead) lines.push(lead);
    if (detail) lines.push(detail);
    if (!lead && !detail)
      lines.push(
        r.todo[actor] ||
          r.waiting[actor] ||
          "You have no action due on this submission.",
      );
    if (pending.length && actor === v.assistant) {
      const awaiting = pending.filter((k) => !answered.includes(k));
      if (awaiting.length)
        lines.push(
          "Awaiting a reply on " +
            new Intl.ListFormat("en").format(
              awaiting.map((k) => waitingTopic(k).toLowerCase()),
            ) +
            ".",
        );
    }
  }
  return each(
    [...new Set(lines)],
    (s) => '<p class="caseLine">' + esc(s) + "</p>",
  );
}
function workflowAnswer(q, route, answer = "") {
  if (route === "source") return sourceAnswer(q, answer);
  if (route === "caseHistory") return historyAnswer(q, answer);
  if (route === "draft" && actor === "morgan") route = "notice";
  if (route === "draft") return answer + localChat(q, "draft");
  const { html, available, prompt } = chatControls(q, route);
  if (route === "blockers" && !answer) {
    const reasons = [
      ...new Set(vals(record.options).flatMap((o) => o.quote || [])),
    ];
    return (
      (reasons.length
        ? "<p>" + each(reasons, (s) => esc(s) + "<br>") + "</p>"
        : caseStatus(q)) +
      '<div class="chatLinks">' +
      btn("panelAnalysis", "View file checks", "soft") +
      html +
      "</div>"
    );
  }
  const requested = ["action", "notice"].includes(route);
  const caption =
    requested && !available && !answer
      ? "<p>That action isn’t available to you at this stage. Nothing has been changed.</p>"
      : "";
  const detail =
    answer ||
    (requested && available && prompt
      ? "<p>" + esc(prompt) + "</p>"
      : caseStatus(q));
  return caption + detail + '<div class="chatLinks">' + html + "</div>";
}
