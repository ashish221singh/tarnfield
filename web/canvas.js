// One conversation per file snapshot and reviewer. Only saved Copilot exchanges cross a reload.
let deskChat = null;
const chatSessions = new Map();
const compactDesk = matchMedia("(max-width: 1130px)");
const still = matchMedia("(prefers-reduced-motion: reduce)");
const lineIcon = (path) =>
  `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
Object.assign(glyphs, {
  Refresh: lineIcon('<path d="M20 10a8 8 0 1 0-1.3 7M20 4v6h-6"/>'),
  MessageCircle: lineIcon('<path d="M5 17a9 9 0 1 1 4 3l-6 1Z"/>'),
  Copy: lineIcon(
    '<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M15 5V4a1 1 0 0 0-1-1H5a2 2 0 0 0-2 2v10a1 1 0 0 0 1 1h1"/>',
  ),
});
const brandStamp = document
  .querySelector(".brand > svg")
  .outerHTML.replace("<svg", '<svg class="stamp"');
const chatBadge = (mode) =>
  `<div class="voice">${brandStamp}<strong>${data?.rehearsal ? "Offline rehearsal" : "Tarnfield Agent"}</strong>${mode ? `<span>${esc(mode)}</span>` : ""}</div>`;
const chatIcon = (cmd, title, pic) =>
  `<button type="button" aria-label="${esc(title)}" title="${esc(title)}" data-do="${cmd}" class="icon">${icon(pic)}</button>`;
let composerResize;
function leaveCanvas() {
  composerResize?.disconnect();
  deskChat = null;
  area.classList.remove("chatDesk");
  shell.classList.remove("inFile");
  $(".deskNav")?.remove();
}
function paintCanvas() {
  const token = JSON.stringify([actor, ...record.state.snapshot]);
  let c = chatSessions.get(token);
  if (!c) {
    c = {
      token,
      reviewer: actor,
      caseId: record.id,
      revision: record.rev,
      turns: [],
      draft: "",
      open: false,
      tab: "Sources",
      doc: null,
    };
    chatSessions.set(token, c);
  }
  if (!c.turns.length) {
    for (const item of readTranscript().filter(
      (x) => !x.id && x.event === record.state.snapshot.at(-1),
    ))
      c.turns.push({
        q: item.q,
        created: item.created,
        local: true,
        restored: true,
        transcript: item.text,
      });
  }
  for (const t of [...(record.copilot || [])].reverse())
    if (!c.turns.some((x) => x.id === t.turn))
      c.turns.push({
        q: t.question,
        id: t.turn,
        created: t.created,
        answer: t.response,
        restored: true,
      });
  c.turns.sort((a, b) => eventDate(a.created) - eventDate(b.created));
  deskChat = c;
  if (view === "Overview" && compactDesk.matches) c.open = false;
  if (view !== "Overview") {
    c.tab = view === "Documents" ? "Sources" : view;
    c.doc = selectedDoc;
    c.open = true;
  }
  area.classList.add("chatDesk");
  shell.classList.add("inFile");
  $(".deskNav")?.remove();
  $(".topLinks").insertAdjacentHTML(
    "afterbegin",
    `<div class="deskNav"><button type="button" class="panelSwitch" aria-label="Case details &amp; history" data-do="dock" aria-controls="filePanel">${icon("PanelRight")}<span>Case details<span> &amp; history</span></span></button></div>`,
  );
  area.innerHTML = `<div class="dialogue">
    <div class="chatScroll" tabindex="0" role="region" aria-label="Submission conversation">
      <div class="reading">${chatBody()}<div class="turns"></div><div class="promptGroup" role="group" aria-label="Suggested questions">${promptGroup()}</div></div>
    </div>
    <div class="composeArea"><button class="taskReturn" data-do="returnTask" hidden></button><div class="composer">
      <button class="toLatest icon" data-do="toLatest" aria-label="Jump to latest" hidden>${icon("ChevronDown")}</button>
      <textarea id="compose" rows="1" maxlength="500" placeholder="${data.rehearsal ? "Search this submission…" : "Ask anything about this submission…"}" aria-label="Ask about this submission"></textarea>
      <div class="composeTools">
        <button class="sendQ" data-do="submitQ" aria-label="Send question"><svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20V4m-7 7 7-7 7 7"/></svg></button>
      </div>
    </div><div class="visuallyHidden announce" role="status"></div></div>
  </div><div class="reference" id="filePanel" role="region" aria-label="Case details &amp; history"></div>`;
  rememberBrief();
  const edit = $("#compose");
  edit.value = c.draft;
  $(".composer").onclick = (e) => {
    if (!e.target.closest("button,label,textarea")) edit.focus();
  };
  composerResize?.disconnect();
  let lastWidth = 0;
  composerResize = new ResizeObserver(([entry]) => {
    const width = entry.contentRect.width;
    if (edit.isConnected && width && lastWidth !== width) {
      lastWidth = width;
      fitComposer(edit);
    }
  });
  composerResize.observe(edit);
  edit.oninput = () => {
    c.draft = edit.value;
    resizeChat();
  };
  edit.onkeydown = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (!c.pending) submitChat();
    }
  };
  $(".chatScroll").onscroll = () => {
    const el = $(".chatScroll");
    if (el)
      $(".toLatest").hidden =
        (!c.turns.length && !$(".threadHistory")) ||
        el.scrollHeight - el.scrollTop - el.clientHeight < 100;
  };
  for (const turn of c.turns) drawTurn(turn);
  resizeChat();
  updateDock();
  if (c.turns.length) chatEnd(true);
  else if ($(".threadHistory")) {
    const list = $(".chatScroll");
    list.scrollTop =
      $(".chatOrigin").getBoundingClientRect().top -
      list.getBoundingClientRect().top -
      28;
  }
}
function fitComposer(input) {
  input.style.height = "auto";
  input.style.height = input.scrollHeight + "px";
  input.style.overflowY =
    input.scrollHeight > input.clientHeight ? "auto" : "hidden";
}
function resizeChat() {
  const input = $("#compose"),
    c = deskChat;
  fitComposer(input);
  $(".promptGroup").hidden = !!(
    input.value.trim() ||
    c.pending ||
    $(".taskForm")
  );
  const send = $(".sendQ");
  send.disabled = !c.pending && !input.value.trim();
  send.classList.toggle("stop", !!c.pending);
  send.setAttribute("aria-label", c.pending ? "Stop waiting" : "Send question");
}
function chatEnd(instant = false) {
  const list = $(".chatScroll");
  list.scrollTo({
    top: list.scrollHeight,
    behavior: instant || still.matches ? "instant" : "smooth",
  });
}
function updateDock() {
  const c = deskChat,
    panel = $(".reference");
  panel.hidden = !c.open;
  $(".dialogue").inert = c.open && compactDesk.matches;
  $("[data-do=dock]").setAttribute("aria-expanded", String(c.open));
  if (!c.open) return;
  const tabs = ["Sources", "Broker mail", "History"];
  const nav = each(
    tabs,
    (name, i) =>
      `<button data-do="context:${i}" aria-pressed="${c.tab === name}">${i === 1 ? "Mail" : name}</button>`,
  );
  panel.innerHTML = `<div class="railTitle"><h2>Case details &amp; history</h2>${chatIcon("reload", "Refresh submission", "Refresh")}${chatIcon("dock", "Close case details", "X")}</div><div class="dockHead">${nav}</div><div class="dockScroll"></div>`;
  const el = $(".dockScroll");
  if (c.tab === "Sources" && !c.doc) {
    el.innerHTML = evidenceRail(record);
  } else if (c.tab === "Sources") {
    const doc = docs().find((d) => c.doc.startsWith(d.key));
    el.innerHTML =
      btn("documents", "Sources", "panelBack", "ChevronLeft") +
      (doc
        ? `<div class="paper">${caseFileTitle(doc)}${sourceBody(doc)}</div>`
        : c.doc === "review"
          ? reviewedFacts()
          : intelligence());
  } else el.innerHTML = c.tab === "History" ? historyView() : thread();
  if (c.tab === "Broker mail" && !c.doc && record.deliveries.length) {
    const current = el.querySelector(".mailItem:last-child");
    el.scrollTop = Math.min(
      el.scrollHeight - el.clientHeight,
      Math.max(
        0,
        current.getBoundingClientRect().top -
          el.getBoundingClientRect().top -
          12,
      ),
    );
  }
  const target = [...el.querySelectorAll("[data-ref]")].find(
    (e) => e.dataset.ref === c.doc || c.doc?.endsWith("-" + e.dataset.ref),
  );
  if (target) {
    const group = target.closest("details");
    if (group) group.open = true;
    target.classList.add("cited");
    if (!target.matches(".pdfPage:first-of-type,.mailItem:first-child"))
      target.scrollIntoView({ block: "nearest" });
  }
  if (compactDesk.matches || c.doc) {
    const focus =
      panel.querySelector(".panelBack") ||
      panel.querySelector(".cited summary") ||
      panel.querySelector('[aria-pressed="true"]');
    focus?.focus({ preventScroll: true });
  }
}
function showDock(tab, doc = null) {
  dialog.close();
  Object.assign(deskChat, { open: true, tab, doc });
  view = tab === "Sources" ? "Documents" : tab;
  selectedDoc = doc;
  updateDock();
}
function closeDock() {
  deskChat.open = false;
  view = "Overview";
  updateDock();
  const source = $(".taskForm")?.resumeAt;
  const target =
    source?.isConnected && source.matches(".sourceGroup button")
      ? source
      : $(".deskNav [data-do=dock]");
  target.focus({ preventScroll: true });
}
compactDesk.addEventListener("change", () => {
  if (deskChat) {
    if (compactDesk.matches) deskChat.open = false;
    updateDock();
  }
});
function canvasEscape() {
  if (deskChat.open && compactDesk.matches) {
    closeDock();
    return true;
  }
  if (document.activeElement === $("#compose")) {
    $("#compose").blur();
    return true;
  }
  return !!$(".taskForm");
}
function canvasHandle(k, arg, code) {
  if (k === "endTask") {
    taskObserver?.disconnect();
    $(".taskForm")?.remove();
    $(".promptGroup").hidden = false;
    contextualGuide();
    $(".taskReturn").hidden = true;
    resizeChat();
    $("#compose").focus({ preventScroll: true });
  } else if (k === "returnTask") {
    const form = $(".taskForm");
    const target = form?.resumeAt?.isConnected ? form.resumeAt : form;
    target?.focus({ preventScroll: true });
    target?.scrollIntoView({
      block: target === form ? "start" : "center",
      behavior: still.matches ? "instant" : "smooth",
    });
  } else if (k === "dock") {
    if (deskChat.open) closeDock();
    else showDock(deskChat.tab, deskChat.doc);
  } else if (k === "context")
    showDock(["Sources", "Broker mail", "History"][arg]);
  else if (k === "mailSent") showDock("Broker mail", "sent-" + arg);
  else if (k === "reviewRecord") showDock("Sources", "review");
  else if (k === "panelAnalysis") showDock("Sources", "analysis");
  else if (k === "source")
    showDock(arg.endsWith("email") ? "Broker mail" : "Sources", arg);
  else if (["thread", "documents", "history"].includes(k))
    showDock(
      {
        thread: "Broker mail",
        documents: "Sources",
        history: "History",
      }[k],
    );
  else if (k === "overview") {
    closeDock();
  } else if (k === "toLatest") chatEnd();
  else if (k === "submitQ") {
    if (deskChat.pending) deskChat.pending.abort();
    else submitChat();
  } else if (k === "canvasDraft") ask(intakeContext().topics);
  else if (k === "suggest") fillChat(decodeURIComponent(arg), true);
  else if (k === "explainAuthority") fillChat(prompts.authority, true);
  else if (k === "question") {
    const topic = (arg || "").split("|")[0];
    fillChat(
      topic === "schedule" &&
        record.checks.schedules[scheduleKey()].city_differences.length
        ? "Why don’t the location counts match?"
        : prompts[topic] || "What should I check next?",
      true,
    );
  } else if (k === "topic") fillChat(prompts[arg], true);
  else if (k === "openDraft") ask(arg ? arg.split(",") : undefined);
  else if (k === "retryQ") fillChat(deskChat.turns[+arg].q, false);
  else if (k === "copyTurn")
    navigator.clipboard
      .writeText(
        deskChat.turns[+arg].copyBody || deskChat.turns[+arg].transcript || "",
      )
      .then(
        () => toast("Copied answer"),
        () => toast("Could not copy answer"),
      );
  else return false;
  return true;
}
function fillChat(q, run) {
  const el = $("#compose");
  if (el.value.trim() && el.value.trim() !== q) {
    el.focus();
    toast("Send or clear your current draft first.");
    return;
  }
  el.value = q;
  el.oninput();
  el.focus();
  if (run && !deskChat.pending) submitChat();
}
function localChat(q, route = agentRoute(q)) {
  const r = record,
    s = r.checks.schedules[scheduleKey()],
    v = r.state;

  if (route === "next") return workflowAnswer(q, route);
  if (route === "schedule" || route === "authority" || route === "request")
    return fileAnswer(q, route);
  if (route === "draft") {
    if (actor !== "sarah" || r.complete || keys(v.decisions).length)
      return (
        "<p>Sarah handles requests for missing information. Open Mail to see the broker conversation.</p>" +
        btn("thread", "Open mail", "soft")
      );
    const ctx = intakeContext();
    const available = keys(data.questions).filter(
      (k) => !v.questions[k] && !ctx.verified.has(k),
    );
    if (!available.length)
      return (
        "<p>There are no more questions to request on this revision.</p>" +
        btn("thread", "Open mail", "soft")
      );

    const picked = keys(data.questions).filter((k) =>
      ({
        schedule: /location|schedule/i,
        installer: /install/i,
        history: /loss|claims|history/i,
        building: /construction|sprinkler/i,
        limits: /limit/i,
        claim_update: /open claim/i,
      })[k]?.test(q),
    );
    const topics = picked.length
      ? picked.filter((k) => available.includes(k))
      : ctx.topics;
    if (picked.length && !topics.length)
      return (
        "<p>Those questions have already been raised. Check the broker conversation before following up.</p>" +
        btn("thread", "Open mail", "soft")
      );
    if (!topics.length)
      return (
        "<p>Choose the details to request. Outstanding requests are already in the broker thread.</p>" +
        btn("ask", "Choose questions", "soft") +
        btn("thread", "See mail", "quiet")
      );
    return `<div class="mailDraft"><div class="draftTitle">${icon("Mail")}<strong>Draft email</strong><small>Unsent</small></div><small>To ${esc(r.contact)} · ${esc(r.agency)}</small><p class="letterText">${esc(brokerLetter(topics))}</p>${btn("openDraft:" + topics.join(","), "Review email", "soft")}</div>`;
  }
  if (
    route === "changes" ||
    /changed|changes|new reply|since|updated|revised/i.test(q)
  ) {
    if (r.rev === 1)
      return (
        "<p>This is the original submission. No broker amendment has arrived.</p>" +
        cite("r1-email")
      );
    return `<p>${each(brokerText(r.messages.at(-1)).split("\n\n"), (escParagraph) => esc(escParagraph) + "<br>")}</p>${cite("r" + r.rev + "-email")}
    ${scheduleChange()}${keys(r.checks.schedules).length > 1 ? (r.checks.active_schedule_candidate ? "<p>The active schedule has been recorded.</p>" : "<p>Check which schedule applies before using the total.</p>") : ""}${brokerProgress()}`;
  }
  if (
    (mentionsSite(q) || /location|sites|rows|warehouses|buildings/i.test(q)) &&
    s.city_differences.length
  ) {
    const cities = r.checks.requested_cities;
    return `<p>The application names ${cities.length} locations. The schedule lists ${s.buildings} buildings at ${s.sites} distinct sites. Check ${esc(s.city_differences.join(", "))} before relying on the ${currency(Number(s.subtotal_usd))} subtotal.</p>
    <table><thead><tr><th>Requested site</th><th>Buildings listed</th></tr></thead><tbody>${each(cities, (x) => `<tr><td>${esc(x)}</td><td>${s.rows.filter((b) => b.address.toLowerCase().includes(x.toLowerCase())).length || "<strong>Missing</strong>"}</td></tr>`)}</tbody></table>${cite(r.checks.application)}${cite(scheduleKey())}
    ${actor === "sarah" && !v.questions.schedule && !r.complete && !keys(v.decisions).length ? '<div class="actions">' + btn("openDraft:schedule", "Ask broker", "soft", "Mail") + "</div>" : ""}`;
  }

  return fileAnswer(q);
}
function aiText(a) {
  if (a.independent_review?.reviews?.some(r => r.verdict === "unsafe")) return noVerifiedAnswer("unsafe");
  if (!a.supported && !a.citations?.length) return noVerifiedAnswer(a.reason);
  const groups = new Map();
  for (const c of a.citations) {
    if (!groups.has(c.id))
      groups.set(c.id, { title: c.title, quotes: new Set() });
    groups.get(c.id).quotes.add(c.quote);
  }
  const evidence = each([...groups], ([id, group]) => {
    const key = id.replace(/^check-/, "").replace(/-loss-\d+$/, "");
    const link = key.startsWith("guide-")
      ? `<a class="source" target="_blank" rel="noopener" href="${guideUrl()}">${esc(group.title)}</a>`
      : cite(key) ||
        btn(
          key.startsWith("event-") || key === "work"
            ? "history"
            : "panelAnalysis",
          group.title,
          "source",
        );
    return `<div class="excerpt">${each([...group.quotes], (q) => `<blockquote>${esc(q)}</blockquote>`)}${link}</div>`;
  });
  if (!a.supported) return `<p>The evidence doesn’t support a verified answer. Check the original wording below.</p>${evidence}`;
  const sources =
    a.citations.length > 1
      ? `<details class="trace answerEvidence"><summary>View evidence · ${groups.size} ${groups.size === 1 ? "source" : "sources"}</summary>${evidence}</details>`
      : evidence;
  const parts = a.explanation.trim().split(/(?<=[.!?])\s+(?=[A-Z])/);
  return (
    `<div class="answerProse"><p>${esc(parts[0])}</p>${parts.length > 1 ? "<p>" + esc(parts.slice(1).join(" ")) + "</p>" : ""}</div>` +
    sources
  );
}
const phases = {
  evidence: "Preparing file evidence",
  studio: "Preparing the review",
  submitting: "Reading your question",
  running: "Waiting for the analysis",
  checking: "Verifying citations",
};
function drawTurn(t) {
  const row = document.createElement("div");
  row.className = "chatTurn";
  const previous =
    deskChat.turns[deskChat.turns.indexOf(t) - 1]?.created ||
    record.history.at(-1)?.created;
  if (t.created && previous && dayOfTurn(t.created) !== dayOfTurn(previous))
    $(".turns").insertAdjacentHTML("beforeend", threadDay(t.created));
  row.innerHTML = `<div class="myQuestion">${esc(t.q)}</div><div class="agentTurn">${chatBadge("")}${turnTime(t.created)}<div class="chatAnswer"></div></div>`;
  $(".turns").appendChild(row);
  if (t.pending) showStage(row, t);
  else writeAnswer(row, t, false);
  return row;
}
function showStage(row, t) {
  if (!row) return;
  row.classList.add("working");
  const state = t.stages.at(-1);
  const status = row.querySelector(".chatAnswer");
  status.innerHTML = `<div class="liveStage" role="status"><span>${esc(phases[state])}</span><small>Step ${t.stages.length} of ${keys(phases).length}</small></div><div class="stepRail" aria-hidden="true">${each(keys(phases), (k) => `<span class="${k === state ? "active" : t.stages.includes(k) ? "checked" : ""}"></span>`)}</div>`;
}
function noVerifiedAnswer(reason) {
  const message = reason === "review_unavailable" ? "The second evidence check didn’t finish. You can retry or open the original sources."
    : reason === "unsafe" ? "I withheld this answer because it failed a safety check. Review the original documents directly."
    : reason === "insufficient" ? "The submitted records don’t establish that detail. Check the source documents or ask the broker to confirm."
    : reason === "coverage_mismatch" ? "I couldn’t match that coverage to the cited request. Check the broker email and application together."
    : reason === "location_mismatch" ? "I couldn’t verify that location. Check the address on the application against the schedule."
    : reason === "contract_mismatch" ? "I couldn’t verify the contract or who signed it. Check the broker’s latest confirmation."
    : reason === "amount_subject" ? "I couldn’t tie that balance to a single claim. Check the claim number and the paid, outstanding and incurred amounts together."
    : reason === "decision_record" ? "I couldn’t confirm that outcome for this coverage. Open case history to check the recorded decisions."
    : reason === "delivery_record" ? "I couldn’t confirm delivery. Check the recorded correspondence in case history."
    : reason === "unsupported_meaning" ? "The evidence doesn’t fully support an answer. Check the original wording before relying on it."
    : "I couldn’t verify that detail. Which part of this submission should I check?";
  return (
    '<p>' + message + '</p><div class="chatLinks">' +
    btn(
      "suggest:" + encodeURIComponent("What should I do next?"),
      "My next step",
      "soft",
    ) +
    btn("documents", "Open sources", "soft", "Files") +
    btn("history", "Case history", "quiet", "Clock3") +
    "</div>"
  );
}
function waitingRecord(t) {
  if (
    !/\b(waiting|pending|outstanding|ask again|already asked|sent to the broker|chase|follow up)\b/i.test(
      t.q,
    )
  )
    return "";
  const { r, pending, answered } = intakeContext();
  const still = pending.filter((k) => !answered.includes(k));
  if (!still.length) return "";
  return (
    '<div class="waitingRecord"><p>These requests have already been sent. ' +
    (answered.length
      ? "Other answers are ready to verify."
      : "You don’t need to send them again.") +
    "</p>" +
    pendingSummary(r, still) +
    "</div>"
  );
}
function renderChatAnswer(t) {
  const { q, route } = turnIntent(t);
  const answer = t.answer?.supported ? aiText(t.answer) : "";
  const withheld = () => t.answer && !t.local ? aiText(t.answer) : noVerifiedAnswer();
  if (
    record.sourceReview &&
    ["next", "status", "action"].includes(caseRoute(q.toLowerCase()))
  )
    return answer
      ? answer +
          '<div class="quickWork">' +
          (record.todo[actor]
            ? btn(
                "sourceNote",
                actor === "sarah"
                  ? "Share review with Morgan"
                  : "Record review",
                "soft",
              )
            : btn("history", "Open history", "soft", "Clock3")) +
          "</div>"
      : actions();
  if (record.sourceReview) return answer || withheld();
  if (!answer && !t.local && waitingRecord(t)) return waitingRecord(t);
  if (
    [
      "draft",
      "status",
      "caseHistory",
      "next",
      "action",
      "source",
      "notice",
      "blockers",
    ].includes(route)
  )
    return workflowAnswer(q, route, answer);
  if (t.local) return localChat(q, route);
  if (!answer) {
    // Only fall back to checks we have computed from the file. A failed
    // interpretation is never presented as verified advice.
    if (
      route === "facts" &&
      topicFor(q) === "history" &&
      /\b(?:claims? history|claims? report|(?:status of )?claim [a-z]-\d+|loss history|loss runs?)\b/i.test(
        q,
      )
    )
      return fileAnswer(q, "history");
    if (
      route === "schedule" &&
      /\b(?:total|calculated|tiv|subtotal|insured value)\b/i.test(q) &&
      !/\b(?:if|why|would)\b/i.test(q)
    )
      return localChat(q, route);
    if (
      route === "changes" ||
      (route === "request" && q === prompts.request) ||
      [
        prompts.history,
        prompts.limits,
        prompts.installer,
        "What’s the installer rule?",
      ].includes(q) ||
      (route === "facts" &&
        (mentionsSite(q) || /\blocations?\b/i.test(q)) &&
        record.checks.schedules[scheduleKey()].city_differences.length)
    )
      return localChat(q, route);
    return withheld();
  }

  const detail = {
    schedule: "View calculation",
    changes: "Compare revisions",
    authority: "Check authority",
    facts: "View claims history",
  }[route];
  if (!detail || (route === "facts" && topicFor(t.q) !== "history"))
    return answer;
  return (
    answer +
    '<details class="clauses"><summary>' +
    detail +
    "</summary>" +
    localChat(t.q, route) +
    "</details>"
  );
}
function writeAnswer(row, t, animate) {
  row.classList.remove("working");
  const answer = row.querySelector(".chatAnswer"),
    idx = deskChat.turns.indexOf(t);
  const text = t.error
    ? t.error.startsWith("I couldn’t verify an answer") &&
      (caseRoute(t.q) || waitingRecord(t))
      ? "<small>Live analysis unavailable · Using the current case record</small>" +
        renderChatAnswer(t)
      : "<p>" + esc(t.error) + "</p>"
    : renderChatAnswer(t);
  const extra = t.error
    ? btn("retryQ:" + idx, "Restore question", "quiet") +
      (text.includes('data-do="documents"')
        ? ""
        : btn("documents", "Open sources", "quiet"))
    : chatIcon("copyTurn:" + idx, "Copy answer", "Copy");
  answer.innerHTML = text + `<div class="turnTools">${extra}</div>`;
  if (t.local) {
    const sources = [
      ...new Set(
        [...answer.querySelectorAll("button.source")].map((e) =>
          e.textContent.trim(),
        ),
      ),
    ];
    if (sources.length > 2 && answer.querySelector(".result")) {
      const summary = document.createElement("details");
      summary.className = "trace";
      summary.innerHTML = `<summary>${sources.length} sources · Revision ${record.rev}</summary>`;
      const seen = new Set();
      for (const link of answer.querySelectorAll("button.source")) {
        if (!seen.has(link.dataset.do)) summary.append(link);
        else link.remove();
        seen.add(link.dataset.do);
      }
      answer.querySelector(".turnTools").before(summary);
    }
  }
  // Only preserve a read-only transcript when the evidence or task changes.
  const copy = answer.cloneNode(true);
  copy
    .querySelectorAll(".turnTools,.trace,button,a")
    .forEach((el) => el.remove());
  for (const row of copy.querySelectorAll("tr")) {
    row.textContent =
      [...row.cells].map((cell) => cell.textContent.trim()).join(" · ") + "\n";
  }
  for (const node of copy.querySelectorAll(
    "p,strong,small,dd,dt,figcaption span,summary",
  ))
    node.append("\n");
  t.transcript = copy.textContent.trim();
  rememberText(t);
  if (copy.querySelector(".mailDraft"))
    t.copyBody = [...answer.querySelectorAll(".mailDraft p")]
      .map((p) => p.textContent)
      .join("\n\n");
  if (!animate || still.matches) return;
  const lead = answer.querySelector("p");
  let delay = 0;
  if (lead && !lead.children.length) {
    const words = lead.textContent.match(/(?:\S+\s*){1,4}/g) || [];
    lead.replaceChildren();
    for (const chunk of words) {
      const span = document.createElement("span");
      span.textContent = chunk;
      lead.append(span);
      span.animate(
        [
          { opacity: 0, filter: "blur(3px)" },
          { opacity: 1, filter: "blur(0px)" },
        ],
        {
          duration: 340,
          delay,
          fill: "backwards",
          easing: "cubic-bezier(.22,.72,.24,1)",
        },
      );
      delay += Math.min(95, 1250 / words.length);
    }
  }
  for (const item of answer.children) {
    if (item === lead || item.matches(".trace")) continue;
    if (item.contains(lead)) {
      for (const sub of item.children) {
        if (sub === lead || sub.matches("strong")) continue;
        sub.animate(
          [
            { opacity: 0, transform: "translateY(10px)" },
            { opacity: 1, transform: "none" },
          ],
          {
            duration: 410,
            delay,
            fill: "backwards",
            easing: "cubic-bezier(.17,.75,.25,1)",
          },
        );
        delay += Math.min(105, 1300 / item.children.length);
      }
      continue;
    }
    item.animate(
      [
        { opacity: 0, transform: "translateY(12px)" },
        { opacity: 1, transform: "translateY(0)" },
      ],
      {
        duration: 460,
        delay,
        fill: "backwards",
        easing: "cubic-bezier(.17,.75,.25,1)",
      },
    );
    delay += 55;
  }
}
async function submitChat() {
  const c = deskChat,
    input = $("#compose"),
    q = input.value.trim(),
    file = record;
  if (!q || c.pending || busy) return;
  const route = agentRoute(q);
  // Every new message follows the same live path, including suggestion chips.
  // The route only selects relevant local controls and evidence displays.
  const interpret = data.interpretation;
  const t = {
    q,
    route,
    local: !interpret,
    created: new Date().toISOString(),
    pending: true,
    stages: ["evidence"],
  };
  const last = c.turns.at(-1);
  const recentLookup =
    interpret && last?.local && !last.error ? last.q : undefined;
  c.turns.push(t);
  const abort = new AbortController();
  c.pending = abort;
  c.draft = "";
  input.value = "";
  resizeChat();
  input.focus({ preventScroll: true });
  drawTurn(t);
  chatEnd();
  let timer;
  try {
    if (!t.local) {
      const job = crypto.randomUUID(),
        url = "files/" + file.id + "/copilot";
      const poll = async () => {
        try {
          const x = await api(url + "/progress/" + job);
          if (!t.pending || !x.stages.length) return;
          if (x.stages.length > t.stages.length) {
            t.stages = x.stages;
            if (deskChat === c)
              showStage(
                $(".turns").querySelectorAll(".chatTurn")[c.turns.indexOf(t)],
                t,
              );
          }
        } catch {
          /* A progress request never resubmits a paid run. */
        }
      };
      timer = setInterval(poll, 650);
      const out = await api(
        url,
        {
          question: q,
          recentLookup,
          actor,
          job,
          snapshot: file.state.snapshot,
          lastTurn: file.copilot?.[0]?.turn || 0,
        },
        abort.signal,
      );
      file.copilot = out.turns;
      if (deskChat === c) record.copilot = out.turns;
      t.id = out.turns[0].turn;
      t.answer = out.turns[0].response;
      t.stages = out.stages;
    }
  } catch (e) {
    t.error = abort.signal.aborted
      ? "Stopped waiting. Refresh this file to check for a completed answer."
      : e.message;
  } finally {
    clearInterval(timer);
    t.pending = false;
    c.pending = null;
    if (!t.error && chatSessions.get(c.token) === c && recent[0] !== file.id) {
      markActive(file.id);
      sidebar();
    }
    if (deskChat === c) {
      const el = $(".chatScroll"),
        follow =
          el.scrollHeight - el.scrollTop - el.clientHeight < 130 || t.local;
      const current =
        $(".turns").querySelectorAll(".chatTurn")[c.turns.indexOf(t)];
      if (current) {
        writeAnswer(current, t, true);
        $(".promptGroup").innerHTML = promptGroup();
        resizeChat();
        $(".announce").textContent = t.error || "Answer ready.";
        if (follow)
          current.scrollIntoView({
            block: "start",
            behavior: still.matches ? "instant" : "smooth",
          });
      }
    }
  }
}
