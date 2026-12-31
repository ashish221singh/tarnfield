"use strict";
const $ = (s) => document.querySelector(s),
  shell = $("#shell"),
  area = $(".scroll"),
  query = $("#query"),
  dialog = $("dialog"),
  phone = matchMedia("(max-width:900px)");
const esc = (x) =>
  String(x ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const each = (arr, fn) => arr.map(fn).join(""),
  icon = (k) => glyphs[k] || "",
  entries = Object.entries,
  keys = Object.keys,
  vals = Object.values;
const role = {
  sarah: "Underwriting assistant",
  morgan: "Underwriter",
  riley: "Senior underwriter",
  jamie: "Chief underwriting officer",
  alex: "Compliance",
};
const names = {
  package: "Both lines",
  property: "Property",
  gl: "General liability",
  schedule: "Location schedule",
  installer: "Installer responsibility",
  history: "Loss history",
  stale_issue: "Out of date",
  period_covered: "Period covered",
  incomplete: "Coverage gap",
  invalid_dates: "Check dates",
  review_old_period: "Old period",
  unknown: "Unconfirmed",
  claim_update: "Claim status",
  building: "Building details",
  limits: "Coverage limits",
  terms: "Terms",
  interest: "Interest",
  review: "Review",
  quote: "Quote",
  refer: "Refer",
  decline: "Decline",
};
const label = (k) => names[k] || String(k || "").replaceAll("_", " "),
  currency = (x) =>
    x == null ? "Unverified" : "$" + Number(x).toLocaleString("en-US"),
  date = (d, full = false) =>
    new Date(d).toLocaleString("en-US", {
      timeZone: "America/New_York",
      ...(full ? { month: "short", day: "numeric" } : {}),
      hour: "numeric",
      minute: "2-digit",
    });
const who = (k) =>
  data.people[k]?.name ||
  {
    inbox: "Shared inbox",
    policy_stand_in: "Policy system",
    superflow: "Tarnfield Agent",
  }[k] ||
  k;
const avatar = (k) =>
  '<span class="avatar">' +
  who(k)
    .split(" ")
    .map((s) => s[0])
    .join("") +
  "</span>";
const btn = (code, text, style = "soft", pic = "") =>
  `<button type="button" class="${style}" data-do="${esc(code)}">${icon(pic)}${esc(text)}</button>`;
const options = (map, val) =>
  each(
    entries(map),
    ([id, v]) =>
      `<option value="${esc(id)}" ${val === id ? "selected" : ""}>${esc(v)}</option>`,
  );
// Keep the native picker and let its displayed value wrap in narrow forms.
const select = (key, title, map, val, required = true) =>
  `<label class="field"><span>${esc(title)}</span><span class="picker">
    <span aria-hidden="true">${esc(map[val] ?? vals(map)[0] ?? "")}</span>${icon("ChevronDown")}
    <select name="${key}" ${required ? "required" : ""}>${options(map, val)}</select>
  </span></label>`;
document.addEventListener("change", ({ target }) => {
  if (target.matches(".picker select"))
    target.parentElement.firstElementChild.textContent =
      target.selectedOptions[0]?.text || "";
});
const check = (key, text, on = false, must = false) =>
  `<label class="check"><input type="checkbox" name="${key}" ${on ? "checked" : ""} ${must ? "required" : ""}>${esc(text)}</label>`;
const note = (title, placeholder = "", key = "why") =>
  `<label class="field">${esc(title)}<textarea name="${key}" placeholder="${esc(placeholder)}" maxlength="1500" required rows="3"></textarea></label>`;
let data,
  actor,
  record,
  scope = "My work",
  tab = 0,
  view = "Overview",
  recent = [],
  offset = 0,
  selectedDoc,
  requestID = 0,
  busy = false,
  timer;
const tabs = (titles, active) =>
  '<div class="tabs">' +
  each(
    titles,
    ([t, n], i) =>
      `<button data-tab="${i}" aria-pressed="${active === i}" class="${active === i ? "active" : ""}">${t}${n == null ? "" : '<span class="count">' + n + "</span>"}</button>`,
  ) +
  "</div>";
function toast(text) {
  const el = $(".toast");
  el.textContent = text;
  el.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (el.hidden = true), 4200);
}
async function api(url, body, signal) {
  const resp = await fetch(
    "/api/" + url,
    body
      ? {
          method: "POST",
          signal,
          headers: {
            ...(body instanceof FormData
              ? {}
              : { "Content-Type": "application/json" }),
            "X-Tarnfield": "demo",
          },
          body: body instanceof FormData ? body : JSON.stringify(body),
        }
      : {},
  );
  const x = await resp.json().catch(() => ({
    error: "Unable to load this file. Refresh to try again.",
  }));
  if (!resp.ok) throw Error(x.error || "Please refresh this submission.");
  if (resp.status === 202 && x.task) {
    return waitForTask(x.task, signal);
  }
  return x;
}
async function waitForTask(task, signal) {
  const deadline = Date.now() + 20 * 60 * 1000;
  while (Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, 1100));
    const response = await fetch("/api/tasks/" + task, {signal});
    if (response.status === 202) continue;
    const result = await response.json();
    if (!response.ok) throw Error(result.error || "Refresh the workspace to check this run.");
    return result;
  }
  throw Error("Processing is taking longer than expected. Refresh to check this run.");
}
function problem(e) {
  if (dialog.open) {
    $("#notice").textContent = e.message;
    $("#notice").scrollIntoView({ block: "nearest" });
  } else toast(e.message);
}
function modal(title, body, action, submit) {
  dialog.innerHTML = `<form><div class="modalhead"><h2 id="modal-title">${esc(title)}</h2><button class="icon" type="button" data-do="close" aria-label="Close">${icon("X")}</button></div><div class="modalbody">${body}<p id="notice" role="alert"></p></div>${action ? `<footer>${btn("close", "Cancel", "quiet")}<button type="submit" class="primary">${esc(action)}</button></footer>` : ""}</form>`;

  if (!dialog.open) dialog.showModal();
  $(".modalbody").scrollTop = 0;
  $("dialog form").onsubmit = async (e) => {
    e.preventDefault();
    if (busy) return;
    const form = e.currentTarget,
      button = form.querySelector("[type=submit]"),
      content = button.textContent;
    try {
      busy = true;
      button.disabled = true;
      button.textContent =
        action === "Receive reply" ? (data.liveReplies ? "Analysing reply…" : "Checking reply…") : "Saving…";
      $("#notice").textContent = "";
      await submit(Object.fromEntries(new FormData(form)));
      dialog.close();
    } catch (err) {
      problem(err);
    } finally {
      busy = false;
      button.textContent = content;
      button.disabled = false;
    }
  };
}
// Stages are emitted by the server. Elapsed time never advances the step.
const replyStages = {
  matching: ["Matching the reply", "Checking the sender and conversation before saving a new revision."],
  saved: ["Reply saved", "Preparing the updated evidence for Tarnfield Agent. The original submission stays in history."],
  running: ["Analysing changes", "The agent compares the reply and attachments with earlier evidence and open questions."],
  validate: ["Checking citations", "Matching the analysis to the source documents and underwriting rules."],
  reviewing: ["Reviewing the findings", "A second agent checks each finding against its cited evidence."],
  correcting: ["Revising disputed findings", "Only unsupported findings go back for one correction."],
  rechecking: ["Checking the corrections", "Any remaining uncertainty will be left for your review."],
  recording: ["Updating the case", "Saving the review and refreshing your open questions."],
};

async function receiveReply({reply}) {
  const job = crypto.randomUUID(), id = record.id;
  const form = dialog.querySelector("form");
  const body = form.querySelector(".modalbody");
  const panel = document.createElement("section");
  panel.className = "replyRun";
  panel.innerHTML = `<div class="replyAgent">${brandStamp}<strong>${data.rehearsal ? "Offline rehearsal" : "Tarnfield Agent"}</strong><time></time></div>
    <div role="status" aria-atomic="true"><h3></h3><p></p></div>
    <div class="replyActivity" aria-hidden="true"></div><small></small>`;
  const hidden = [...form.querySelectorAll(".modalhead button, .modalbody > :not(#notice), footer")];
  hidden.forEach(el => el.hidden = true);
  body.prepend(panel);
  const title = form.querySelector("h2"), original = title.textContent;
  title.textContent = "Processing broker reply";
  panel.tabIndex = -1;
  panel.focus({preventScroll:true});
  const start = performance.now();
  let phase, polling = false;
  function update(stage) {
    if (!replyStages[stage] || stage === phase) return;
    phase = stage;
    const [heading, detail] = replyStages[stage];
    panel.dataset.stage = stage;
    panel.querySelector("h3").textContent = heading;
    panel.querySelector("p").textContent = detail;
    panel.querySelector("small").textContent = stage === "matching"
      ? "Keep this window open while the reply is matched."
      : "Reply saved in Mail. You don’t need to submit it again.";
  }
  update("matching");
  async function tick() {
    const elapsed = Math.floor((performance.now() - start) / 1000);
    panel.querySelector("time").textContent = Math.floor(elapsed / 60) + ":" + String(elapsed % 60).padStart(2,"0");
    if (polling || !data.liveReplies) return;
    polling = true;
    try {
      const {stages} = await api(`files/${id}/reply/progress/${job}`);
      update(stages.at(-1));
    } catch {
      // Only the original POST can determine success. Never replay it.
    } finally { polling = false; }
  }
  const timer = setInterval(tick, 1000);
  panel.querySelector("time").textContent = "0:00";
  try {
    await act("reply", { reply, job }, "Broker reply received.");
  } catch (error) {
    if (phase !== "matching")
      throw Error("The reply was saved. Refresh this case to check the analysis before taking another action.");
    throw error;
  } finally {
    clearInterval(timer);
    panel.remove();
    title.textContent = original;
    hidden.forEach(el => el.hidden = false);
  }
}
function menu(show) {
  shell.classList.toggle("show", show);
  $("main").inert = show;
  $("#panel").setAttribute("aria-expanded", show);
  const opened = !shell.classList.contains("hide");
  const toggle = $("#railToggle");
  toggle.setAttribute("aria-expanded", opened);
  toggle.title = opened ? "Collapse sidebar" : "Expand sidebar";
  toggle.setAttribute("aria-label", toggle.title);
}
function search() {
  if (busy) return;
  shell.classList.remove("hide");
  menu(phone.matches);
  query.focus();
  query.select();
}
function setup(x) {
  data = x;
  actor = x.actor;
  $(".profile").innerHTML =
    avatar(actor) +
    `<span class="profileName"><strong>${who(actor)}</strong><small>${role[actor]}</small></span>` +
    icon("ChevronDown");
  const profile = $(".profile");
  profile.title = "Switch role · " + who(actor) + " · " + role[actor];
  profile.insertAdjacentHTML(
    "beforeend",
    '<span class="visuallyHidden">Switch role</span>',
  );
}
async function start(b = {}, keep = false) {
  const id = keep && record?.id;
  const firstLoad = !data;
  const x = await api("start", b);
  if (firstLoad && !b.fresh) {
    try {
      const ids = JSON.parse(
        sessionStorage.getItem("tarnfield.recent") || "[]",
      );
      recent = [...new Set(ids)].filter((id) =>
        x.items.some((r) => r.id === id),
      );
    } catch {
      // A tab with storage disabled can still use in-memory navigation.
    }
  }
  setup(x);
  dialog.close();
  menu(false);
  if (b.fresh) {
    chatSessions.clear();
    setRecent([]);
  }
  scope = actor === "alex" && !x.items.some(r => r.inspectionStatus?.total) ? "Shared submissions" : "My work";
  query.value = "";
  tab = firstWorkTab(scope);
  offset = 0;
  if (firstLoad && !x.intake && !x.pending && x.items.some((item) => item.id === linkedFile))
    return openFile(linkedFile);
  if (id) await openFile(id, true);
  else draw();
}
// Navigation selects an existing row in place. Only completed work bumps it.
function setRecent(ids) {
  recent = ids;
  try {
    sessionStorage.setItem("tarnfield.recent", JSON.stringify(ids));
  } catch {
    // Keep working in this tab even if storage is unavailable.
  }
}
function markActive(id) {
  if (recent[0] === id) return;
  setRecent([id, ...recent.filter((key) => key !== id)]);
  $("nav").scrollTop = 0;
}
function sidebar() {
  const navItem = (name, svg, count = "") =>
    `<button data-scope="${name}" title="${name}" ${!record && !query.value && scope === name ? 'class="active" aria-current="page"' : ""}>${icon(svg)}<span>${name}</span><small>${count}</small></button>`;
  $("nav").innerHTML =
    navItem(
      "My work",
      "Inbox",
      data.items.filter((r) => r.todo[actor]).length,
    ) +
    navItem("Shared submissions", "Files") +
    (recent.length ? "<h3>Recent</h3>" : "") +
    each(
      recent.map((id) => data.items.find((r) => r.id === id)).filter(Boolean),
      (r) =>
        `<button data-file="${r.id}" title="${esc(r.name)}" ${record?.id === r.id ? 'class="active" aria-current="page"' : ""}>${icon("FileText")}<span>${esc(r.name)}</span></button>`,
    );
}
function roleOptions() {
  return each(
    keys(role),
    (id) =>
      `<button class="person" data-do="as:${id}" type="button" aria-pressed="${id === actor}">${avatar(id)}<span>${who(id)}<small>${role[id]}</small></span>${icon(id === actor ? "Check" : "ChevronRight")}</button>`,
  );
}
function people() {
  modal(
    "Switch demo profile",
    `<p>Follow the same file through the team. Each person has different responsibilities.</p>` +
      roleOptions(),
  );
}
const picker = $("#rolePicker");
let roleTrigger;
for (const button of document.querySelectorAll("[popovertarget=rolePicker]")) {
  button.addEventListener("click", (e) => {
    if (busy || !data || $(".taskForm")) {
      e.preventDefault();
      if ($(".taskForm"))
        toast("Finish or close the open task before switching roles.");
      return;
    }
    roleTrigger = button;
  });
}
function positionPicker() {
  if (!roleTrigger || !picker.matches(":popover-open")) return;
  const trigger = roleTrigger.getBoundingClientRect();
  if (!trigger.width) return picker.hidePopover();
  const fromSidebar = roleTrigger.classList.contains("profile");
  picker.style.left =
    Math.max(
      10,
      Math.min(
        window.innerWidth - picker.offsetWidth - 10,
        fromSidebar ? trigger.left : trigger.right - picker.offsetWidth,
      ),
    ) + "px";
  picker.style.top =
    Math.max(
      10,
      fromSidebar ? trigger.top - picker.offsetHeight - 6 : trigger.bottom + 8,
    ) + "px";
}
picker.addEventListener("beforetoggle", (e) => {
  if (e.newState === "open") {
    picker.innerHTML =
      '<div class="pickerTitle">Switch demo role</div>' + roleOptions();
    requestAnimationFrame(positionPicker);
  }
});
picker.addEventListener("toggle", (e) => {
  if (e.newState === "closed") picker.replaceChildren();
  else {
    positionPicker();
    picker.querySelector("[aria-pressed=true]").focus({ preventScroll: true });
  }
});
document.addEventListener(
  "keydown",
  (e) => {
    if (!picker.matches(":popover-open")) return;
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      picker.hidePopover();
      roleTrigger.focus({ preventScroll: true });
    } else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) {
      e.preventDefault();
      const choices = [...picker.querySelectorAll("button")];
      const index = choices.indexOf(document.activeElement);
      const to =
        e.key === "Home"
          ? 0
          : e.key === "End"
            ? choices.length - 1
            : (index + (e.key === "ArrowDown" ? 1 : -1) + choices.length) %
              choices.length;
      choices[to].focus();
    }
  },
  true,
);
window.addEventListener("resize", positionPicker);
function demo() {
  if (data.uploadOnly) return ownSubmission();
  if (data.library.length) return samplePicker();
  modal(
    "Try the workflow",
    `<p>Start as Sarah. Open a case below and follow the next action. Use Roles in the simulation guide to change roles without losing your place.</p>` +
      each(
        data.items.map((r) => [r.id, r.name, r.action]),
        ([id, title, body]) =>
          `<button type="button" class="person" data-file="${esc(id)}"><span>${esc(title)}<small>${esc(body)}</small></span>${icon("ChevronRight")}</button>`,
      ) +
      "<p>Private sample workspace · Broker mail and policy entries are simulated. Times on incoming emails use the sample calendar.</p>" +
      btn("reset", "Start a fresh workspace"),
  );
}
const title = () => (query.value.trim() ? "Search results" : scope);

// The register pairs each task with its owner, independent of the current viewer.
function assignmentsFor(r) {
  const active = entries(r.todo).filter(([id]) => id !== "alex");
  return active.length ? active : entries(r.waiting);
}
function firstWorkTab(view) {
  return actor === "alex" && view === "My work" &&
    data.items.some(r => r.inspectionStatus?.done) &&
    !data.items.some(r => r.todo[actor]) ? 1 : 0;
}
function queueItem(r, mine, single) {
  const audit = actor === "alex" ? r.inspectionStatus : null;
  const progress = audit?.total
    ? `<small class="auditProgress${audit.done ? " finished" : ""}">${audit.done ? icon("Check") : ""}${audit.finished} of ${audit.total} inspected</small>` : "";
  const waiting = mine && tab === 1;
  const assignments = mine
    ? [[actor, audit ? r.action : waiting ? r.waiting[actor] : r.todo[actor]]]
    : assignmentsFor(r);
  const due = r.answered ? "Replied" : r.due || (single ? "No deadline" : "—");
  const displayTask = (action) =>
    ({
      "Review package": "Review property and liability",
      "Review PROPERTY": "Review property",
      "Review GL": "Review general liability",
    })[action] || action;
  const tasks = assignments.length
    ? each(
        assignments,
        ([id, action]) =>
          `<div class="workPair"><span class="workAction">${esc(displayTask(action))}</span>${mine ? "" : `<span class="workOwner">${esc(who(id))}</span>`}</div>`,
      )
    : `<div class="workPair"><span class="workAction">${r.complete ? "Completed" : "No pending task"}</span><span class="workOwner unowned">—</span></div>`;
  return `<div class="workRow${single ? " solo" : ""}" role="listitem">
    <div class="workCompany"><span class="tile" data-tint="${data.items.indexOf(r) % 5}">${icon(r.logo)}</span>
      <div><button class="open" data-file="${r.id}" aria-describedby="task-${r.id}">${esc(r.name)}</button>
      <small>${esc(r.agency)}${single ? " · " + esc(r.id) : ""}</small></div>
    </div>
    <div class="workTasks" id="task-${r.id}">
      ${r.manual && !audit ? "<small>Manual review required</small>" : single ? "<small>Next action</small>" : ""}${tasks}${progress}
      ${mine && !audit && r.rev > 1 ? "<small>Updated " + date(r.last, true) + "</small>" : ""}
    </div>
    <div class="workDue ${due === "Today" ? "dueNow" : ""}"><small>${r.answered ? "Broker reply" : "Reply due"}</small>${esc(due)}</div>
    <div class="workTime"><small>${mine && audit?.done ? "Inspected" : "Received"}</small>${mine && audit?.done ? date(eventDate(audit.last).toISOString(), true) : date(r.received)}</div>
    <span class="workArrow" aria-hidden="true">${single ? "Open submission" : ""}${icon("ChevronRight")}</span>
  </div>`;
}
function draw(restore = false, transition = "enter") {
  leaveCanvas();
  requestID++;
  record = null;
  if (location.search.includes("file="))
    history.replaceState(null, "", location.pathname);
  sidebar();
  $(".trail").replaceChildren();
  document.title = title();
  const term = query.value.trim().toLowerCase();
  const list = term
    ? data.items.filter((r) =>
        [r.name, r.id, r.agency, r.contact, ...vals(r.todo), ...vals(r.waiting)]
          .join(" ")
          .toLowerCase()
          .includes(term),
      )
    : data.items;
  const mine = title() === "My work",
    groups = mine
      ? [
          [
            actor === "alex" ? "To inspect" : "Needs action",
            list.filter((r) => r.todo[actor]),
          ],
          actor === "alex"
            ? ["Completed", list.filter(r => r.inspectionStatus?.done)]
            : ["Waiting", list.filter((r) => r.waiting[actor] && !r.todo[actor])],
        ]
      : [
          ["All", list],
          ["Active", list.filter((r) => !r.complete)],
          ["Completed", list.filter((r) => r.complete)],
        ];
  const rows = groups[tab][1];
  const single = mine && !tab && rows.length === 1;
  const heading = mine && tab ? "Status" : "Next action";
  const empty =
    term && !list.length
      ? "No matching submissions"
      : mine
        ? tab
          ? actor === "alex" ? "No completed inspections yet" : "Nothing waiting"
          : "You’re caught up"
        : tab === 2
          ? "No completed submissions yet"
          : "No active submissions";
  area.innerHTML = `<div class="wrap queue ${mine ? "personal" : "shared"} ${transition}">
    ${intakeBanner()}
    <div class="workTitle"><h1>${title()}</h1>
    ${term ? btn("clear", query.value.trim(), "chip", "X") : ""}</div>
    ${
      !term && !data.items.length
        ? emptyInbox()
        : tabs(
            groups.map(([k, list]) => [k, list.length]),
            tab,
          )
    }
    ${
      !term && !data.items.length
        ? ""
        : rows.length
          ? `<div class="workPaper">
      ${single ? "" : `<div class="workRow workHead" aria-hidden="true"><span>Insured &amp; broker</span><div class="workPair"><span>${heading}</span>${mine ? "" : '<span class="workOwner">Assigned to</span>'}</div><span>${mine && actor === "alex" ? "Broker reply" : "Reply due"}</span><span>${mine && actor === "alex" && tab ? "Inspected" : "Received"}</span></div>`}
      <div role="list" aria-label="Submissions">${each(rows, (r) => queueItem(r, mine, single))}</div>
    </div>`
          : `<div class="empty" role="status"><h2>${empty}</h2>${term && !list.length ? "Try the insured, broker or submission number." : mine ? '<button data-scope="Shared submissions">View shared submissions</button>' : '<button data-tab="0">Show all</button>'}</div>`
    }
    </div>`;
  area.scrollTop = restore ? offset : 0;
  contextualGuide();
}
async function openFile(id, keep = false) {
  recentIntake = null;
  const t = ++requestID;
  if (!record && !keep) offset = area.scrollTop;
  const notice = document.createElement("div");
  notice.className = "loadingFile fileWait";
  notice.setAttribute("role", "status");
  notice.innerHTML = brandStamp + "Opening submission…";
  const timer = setTimeout(() => {
    if (t === requestID) shell.append(notice);
  }, 240);
  let result;
  try {
    result = await api("files/" + id);
  } finally {
    clearTimeout(timer);
    notice.remove();
  }
  if (t !== requestID) return;
  record = result;
  history.replaceState(null, "", "?file=" + encodeURIComponent(id));
  view = "Overview";
  selectedDoc = null;
  if (!recent.includes(id)) markActive(id);
  render();
}
async function act(
  command,
  payload = {},
  success = "Saved",
  next = "Overview",
) {
  const id = record.id;
  const result = await api("files/" + id, {
    ...payload,
    command,
    actor,
    snapshot: record.state.snapshot,
  });
  setup(result.queue);
  record = result.file;
  markActive(id);
  const fromMail = deskChat?.open && deskChat.tab === "Broker mail";
  view =
    fromMail && ["reply", "ask", "respond"].includes(command)
      ? "Broker mail"
      : next;
  selectedDoc = null;
  render();
  const confirmation = $(".chatOrigin .currentMoment");
  confirmation.classList.add("savedAction");
  confirmation.textContent = success;
  $(".announce").textContent = success;
  $(".chatOrigin").setAttribute("tabindex", "-1");
  $(".chatOrigin").focus({ preventScroll: true });
}
function render() {
  const r = record;
  sidebar();
  document.title = r.name;
  $(".trail").innerHTML =
    btn(
      "back",
      title(),
      "queueLink",
      title() === "My work" ? "Inbox" : "Files",
    ) +
    '<i aria-hidden="true">/</i><span>' +
    esc(r.id) +
    "</span>";
  paintCanvas();
  contextualGuide();
}
function docs() {
  return record.messages.flatMap((m) =>
    m.files.map((d) => ({
      ...d,
      key: "r" + m.revision + "-a" + d.ordinal,
      rev: m.revision,
    })),
  );
}
const first = (k) => who(k).split(" ")[0];
const srcButton = (id, title) =>
  btn(
    "source:" + id,
    title,
    "source",
    id.endsWith("email")
      ? "Mail"
      : docs().some((d) => id.startsWith(d.key) && d.evidence?.sheet)
        ? "Sheet"
        : "FileText",
  );
function cite(id) {
  if (id.includes("email"))
    return srcButton(
      id,
      "Broker email" +
        (record.rev > 1 ? " · v" + id.split("-")[0].slice(1) : ""),
    );
  const d = docs().find((d) => id.startsWith(d.key));
  const loc = id.includes("!")
    ? " · " + id.split("!").at(-1)
    : /-p[0-9]+$/.test(id)
      ? " · p. " + id.split("-p").at(-1)
      : "";
  return d
    ? srcButton(id, d.filename + (d.rev > 1 ? " · v" + d.rev : "") + loc)
    : "";
}
// PostgreSQL JSON keys and browser insertion order are not a revision timeline.
function revisionOf(id) {
  return Number(/^r(\d+)-/.exec(id)?.[1] || 0);
}
function orderedSources(map) {
  return keys(map).sort((a, b) => revisionOf(a) - revisionOf(b) || a.localeCompare(b, "en", {numeric: true}));
}
function schedulePair(t) {
  const ids = orderedSources(t.schedules);
  const latest = ids.at(-1);
  const prior = ids.findLast(id => revisionOf(id) < revisionOf(latest));
  if (!prior || [latest,prior].some(id => ids.filter(k => revisionOf(k) === revisionOf(id)).length !== 1)) return null;
  return {latest, prior, current:t.schedules[latest], previous:t.schedules[prior]};
}
function scheduleDescription(t) {
  const pair = schedulePair(t);
  if (!pair) return "More than one schedule is present. Confirm which buildings each file covers before comparing values.";
  const chosen = t.active_schedule_candidate;
  const selection = chosen ? "Revision " + revisionOf(chosen) + " is selected for review." :
    "Confirm whether the new file replaces the full schedule.";
  return `Revision ${revisionOf(pair.prior)} lists ${currency(pair.previous.subtotal_usd)}. Revision ${revisionOf(pair.latest)} lists ${currency(pair.current.subtotal_usd)}. ${selection}`;
}
function scheduleKey() {
  const t = record.checks;
  return t.active_schedule_candidate || orderedSources(t.schedules).at(-1);
}
function reportKey() {
  const t = record.checks;
  return t.active_report_candidate || orderedSources(t.reports).at(-1);
}
const guideUrl = () => "/guide?version=" + encodeURIComponent(record.checks.guide);
const splitText = () => record.splitInstruction?.excerpt;
function guidance(risksOnly = false) {
  const r = record,
    t = r.checks,
    v = r.state,
    s = t.schedules[scheduleKey()],
    report = t.reports[reportKey()],
    lines = [];
  const add = (a, b, ref) =>
    lines.push(
      `<section class="finding">${icon(a === "Check the application" ? "ClipboardList" : "CircleAlert")}<div><h3>${esc(a)}</h3><p>${esc(b)}</p>${ref ? cite(ref) : ""}${a === "Who hires the installer?" ? cite("r" + r.rev + "-email") : a === "Check the missing location" ? cite(t.application) : ""}</div></section>`,
    );
  if (s.city_differences.length)
    add(
      "Check the missing location",
      `The schedule lists ${s.buildings} buildings across ${s.sites} sites. Confirm ${s.city_differences.join(", ")} before using the subtotal.`,
      scheduleKey(),
    );
  if (keys(t.schedules).length > 1)
    add(
      "Revised schedule",
      scheduleDescription(t),
      "r" + revisionOf(orderedSources(t.schedules).at(-1)) + "-email",
    );
  if (!v.review && (r.hints.conflict || r.hints.installer === "subcontract"))
    add(
      "Who hires the installer?",
      r.rev > 1
        ? "Check the broker’s latest answer against the application."
        : "Compare the broker’s note with the application. The contract determines whether a referral is required.",
      t.application,
    );
  if (!report)
    add(
      "Claims history needed",
      "Obtain five years of readable loss history, issued within 90 days.",
      docs().find((d) => d.problem)?.key,
    );
  else if (report.status !== "period_covered")
    add(
      report.status === "stale_issue"
        ? "Request an updated claims report"
        : "Check claims history",
      reportNote(report),
      reportKey(),
    );
  if (r.hints.scan)
    add(
      "Unreadable continuation",
      "Inspect the original scan and request a readable copy before relying on the report.",
      docs().find((d) => d.evidence?.manual_pages?.length)?.key,
    );
  const activeClaims = t.claims.filter((c) =>
    c.source.startsWith(reportKey() + "-"),
  );
  const riskStart = lines.length;
  for (const c of activeClaims.filter(
    (c) => c.status === "Open" || c.check !== "reconciled",
  ))
    add(
      "Claim " + c.claim + " · " + c.status,
      currency(c.incurred) +
        " incurred, including " +
        currency(c.outstanding) +
        " outstanding. Verify the carrier’s current position.",
      c.source,
    );
  const issues = t.issues.filter(
    (i) =>
      i.kind === "mandatory_referral" ||
      i.rule === "P2" ||
      (i.rule === "F1" && i.reason.includes("page")),
  );
  for (const i of issues.filter(
    (i, j) => issues.findIndex((a) => a.reason === i.reason) === j,
  ))
    add(
      i.rule +
        " · " +
        (i.kind === "mandatory_referral"
          ? "Referral required"
          : "Verify evidence"),
      label(i.reason),
      i.source,
    );
  if (risksOnly) return lines.slice(riskStart).join("");
  if (!lines.length)
    add(
      "Check the application",
      `Confirm the business activity, building use and installation arrangements. Check ${s.sites === 1 ? "the location" : "all " + s.sites + " locations"} against the original request.`,
      t.application,
    );
  if (actor === "sarah" && riskStart && lines.length > riskStart)
    return (
      lines.slice(0, riskStart).join("") +
      '<details class="moreRisk"><summary>Underwriting checks · ' +
      (lines.length - riskStart) +
      "</summary>" +
      lines.slice(riskStart).join("") +
      "</details>"
    );
  return lines.join("");
}
function intelligence() {
  return analysisPanel();
}
// Use the same role-aware next step for the opening message and follow-up questions.
function actions() {
  const ctx = intakeContext();
  const brief = $(".startBrief");
  const intake =
    !ctx.r.sourceReview && isIntake(ctx) ? intakeOutcome(ctx) : null;
  const lead =
    intake?.title || brief.querySelector(":scope > .briefTitle")?.innerText;
  const detail =
    intake?.lead || brief.querySelector(":scope > .chatLead")?.innerText;
  const primary = brief.querySelector(".quickWork .primary");
  const scope = primary
    ?.closest(".decisionRow")
    ?.querySelector("h3")?.innerText;
  const line = scope ? scope.split(" · ")[0] : "";
  const next = primary
    ? primary.textContent.trim() +
      (line && !line.includes("Reply to") ? " · " + line : "")
    : "";
  const done = ctx.r.complete || (!ctx.r.todo[actor] && !primary);
  const action = primary
    ? btn(primary.dataset.do, next, "soft")
    : done
      ? btn("history", "Open history", "soft", "Clock3")
      : "";
  return (
    '<div class="result"><strong>' +
    esc(lead || "Your next step") +
    "</strong>" +
    (detail ? "<p>" + esc(detail) + "</p>" : "") +
    (action ? '<div class="quickWork">' + action + "</div>" : "") +
    "</div>"
  );
}
function firstName() {
  return record.contact.split(" ")[0];
}
function fileMetrics() {
  const r = record,
    v = r.state,
    t = r.checks,
    s = t.schedules[scheduleKey()],
    report = t.reports[reportKey()],
    review = v.review?.details;
  const verified =
    t.authority.complete_inventory &&
    !s.city_differences.length &&
    review?.facts.values_verified;
  const amount = Number(s.subtotal_usd);
  return `<div class="metrics">${each(
    [
      [
        verified
          ? "Insured value"
          : keys(t.schedules).length > 1 && !t.active_schedule_candidate
            ? "Proposed total"
            : "Schedule subtotal",
        currency(amount),
        scheduleKey(),
      ],
      [
        "Locations",
        s.sites +
          (t.requested_cities.length ? " of " + t.requested_cities.length : ""),
        scheduleKey(),
      ],
      [
        "Claims history",
        !report
          ? "Missing"
          : report.status === "period_covered"
            ? "Received"
            : label(report.status),
        reportKey(),
      ],
    ],
    ([title, value, key]) =>
      `<button data-do="${key ? "source:" + key : "documents"}"><small>${title}</small><strong>${value}</strong></button>`,
  )}</div>`;
}
function brokerLetter(topics) {
  const copy = record.clarification;
  return [
    copy.greeting,
    ...[...topics].sort().map((k) => copy.questions[k]),
    copy.closing,
  ].join("\n\n");
}
function ask(preferred) {
  const r = record,
    available = keys(data.questions).filter((k) => !r.state.questions[k]);
  const chosen = Array.isArray(preferred)
    ? preferred
    : available.includes(preferred)
      ? [preferred]
      : r.topics;
  const selected = available.filter((k) => chosen.includes(k));
  const form = taskForm(
    "Email draft",
    `<div class="mailAddress"><span>To</span><strong>${esc(r.contact)}</strong><small>${esc(r.messages[0].sender)}</small></div>
    <div class="mailSubject"><span>Re</span>${esc(r.name)}</div>
    <div id="draft" aria-live="polite">${selected.length ? esc(brokerLetter(selected)) : ""}</div>
    <details class="draftTopics" ${selected.length ? "" : "open"}><summary>${icon("ClipboardList")} Edit questions ${icon("ChevronDown")}</summary>
    <p>Select the approved questions to include in your reply.</p>
    ${each(available, (k) => check(k, label(k), selected.includes(k)))}</details>`,
    "Send reply",
    (b) => {
      const topics = available.filter((k) => b[k]);
      if (!topics.length) throw Error("Choose a question first.");
      return act(
        "ask",
        { topics, operation: crypto.randomUUID() },
        "Reply sent to " + r.contact + ".",
      );
    },
  );
  if (!form) return;
  const update = () => {
    const picked = available.filter((k) => form.elements.namedItem(k).checked);
    form.querySelector("#draft").textContent = picked.length
      ? brokerLetter(picked)
      : "Select a question below to draft your reply.";
    form.querySelector("[type=submit]").disabled = !picked.length;
  };
  form.onchange = update;
  update();
}
function resolve(topic) {
  const r = record,
    src = r.answers[topic];
  const delivery = r.deliveries.find(
    (d) => d.operation_id === r.state.questions[topic]?.operation,
  );
  const sentQuestion =
    delivery?.payload.text?.split(/\r?\n\r?\n/)[
      1 + delivery.payload.topics.indexOf(topic)
    ];
  if (!keys(src).length) {
    toast("A later readable source is required. Keep this question open.");
    return;
  }
  const form = taskForm(
    "Verify " + label(topic).toLowerCase(),
    `<div class="reviewContext"><small>What we asked ${esc(firstName())}</small><p>${esc(sentQuestion || data.questions[topic])}</p></div>${keys(src).length > 1 ? select("source", "Supporting evidence", src, keys(src).at(-1)) : '<input type="hidden" name="source" value="' + esc(keys(src)[0]) + '">'}<div id="answerSource"></div>${note("How does this resolve the question?", "Cite the relevant change.")}`,
    "Confirm answer",
    (b) => act("resolve", { ...b, topic }, label(topic) + " verified."),
  );
  if (!form) return;
  const show = () => {
    const id = form.elements.source.value;
    const sheet = r.checks.schedules[id];
    $("#answerSource").innerHTML =
      (sheet
        ? scheduleChange() || fileMetrics()
        : answerExcerpt(topic, id)
          ? '<div class="reviewContext"><small>' +
            esc(
              id.endsWith("-email") ? "From " + r.contact : "From the document",
            ) +
            "</small><p>" +
            esc(answerExcerpt(topic, id)) +
            "</p></div>"
          : topic === "history"
            ? '<div class="reviewContext"><small>Claims report</small><p>' +
              esc(reportSummary(id)) +
              "</p></div>"
            : "") + cite(id);
  };
  form.elements.source.onchange = show;
  show();
}
function decision(line, choice) {
  const recipient = choice === "jamie" || choice === "riley" ? choice : null,
    action = recipient ? "refer" : choice;
  const text = recipient
    ? "Refer to " + who(recipient)
    : action === "quote"
      ? "Approve preparation of terms"
      : "Record decline";
  const h = record.state.recommendation?.details;
  const verified = record.state.review?.details.facts;
  const scopeLabel =
    line === "package" ? "Property and general liability" : label(line);
  const schedule = record.checks.schedules[verified?.schedule];
  taskForm(
    text,
    `<p class="caseLabel">${esc(record.name)} · ${scopeLabel}</p>
    <div class="reviewContext"><small>${recipient ? "Referral" : "Decision"} · ${esc(who(actor))}</small>
    <p>${recipient ? first(recipient) + " must accept before reviewing. Morgan keeps responsibility for the broker reply." : action === "quote" ? "This authorizes preparation of terms. Morgan sends the notice. Pricing and binding stay in the policy system." : "Explain which exception permits a decline. Morgan will send the broker’s notice."}</p>
    ${schedule && line !== "gl" ? '<div class="contextValue"><span>' + (verified.values_verified ? "Verified property value" : "Unverified subtotal") + "</span><strong>" + currency(schedule.subtotal_usd) + "</strong></div>" : ""}
    <div class="sourceGroup">${btn("reviewRecord", "Review details", "source", "ClipboardList")}${btn("documents", "Sources", "source", "Files")}</div></div>
    ${note(recipient ? "Why are you referring this file?" : "Decision rationale", recipient ? "Which limit or exception requires another reviewer?" : "Which facts and guide provisions support your decision?")}
    ${h?.handoff ? "" : check("manual", "I reviewed the evidence directly. This revision has no verified recommendation.", false, true)}`,
    recipient
      ? "Send referral"
      : action === "quote"
        ? "Record quote decision"
        : "Record decline",
    (b) =>
      act(
        "decide",
        {
          action,
          line,
          recipient,
          why: b.why,
          manual: b.manual
            ? "Reviewer confirmed independent evidence review. No current verified agent report."
            : null,
        },
        recipient
          ? "Referral sent to " + who(recipient) + "."
          : action === "quote"
            ? "Quote decision recorded."
            : "Decline recorded.",
      ),
  );
}
function respond(line) {
  const kind = record.state.decisions[line]?.details.action || "interest";
  const intro = {
    interest: "We are interested in reviewing",
    quote: "We have decided to offer terms for",
    decline: "We have declined",
  }[kind];
  taskForm(
    "Preview reply",
    `<div class="mailAddress"><span>To</span><strong>${esc(record.contact)}</strong><small>${esc(record.messages[0].sender)}</small></div><div class="mailSubject"><span>Re</span>${esc(record.name)}</div><div class="noticeText">${intro} ${{ package: "the combined package", gl: "general liability", property: "property" }[line]}.${kind === "interest" ? " This is subject to underwriting review." : ""}</div>`,
    "Send reply",
    () =>
      act(
        "respond",
        { line, operation: crypto.randomUUID() },
        "Reply sent to " + record.contact + ".",
      ),
  );
}
async function handle(code) {
  const [k, arg, extra] = code.startsWith("source:")
    ? ["source", code.slice(7)]
    : code.split(":");
  if (k === "panel") {
    if (phone.matches) {
      const open = !shell.classList.contains("show");
      menu(open);
      (open ? $("aside .mobile") : $("#panel")).focus();
    } else {
      shell.classList.toggle("hide");
      menu(false);
    }
    contextualGuide();
    return;
  }
  if (k === "locate") return locateStep();
  if (k === "guide")
    return guideMode($("#walkthrough").hidden ? "open" : "min");
  if (k === "minGuide") return guideMode("min");

  if (k === "search") return search();
  if (["as", "demo", "reply", "people"].includes(k) && $(".taskForm")) {
    toast("Finish or close the current task before changing the simulation.");
    return;
  }
  if (k === "people") return people();
  if (k === "demo") return demo();
  if (k === "as") {
    if (picker.matches(":popover-open")) picker.hidePopover();
    if (arg === actor) {
      dialog.close();
      return;
    }
    await start({ actor: arg }, true);
    return;
  }
  if (k === "close") return dialog.close();
  if (k === "reloadQueue") return location.replace("/");
  if (k === "reset" && data.library.length)
    return modal(
      "Start fresh?",
      "<p>Start with an empty queue as Sarah. The current cases and chats will no longer be available in this session.</p><p>This changes the workspace. It does not delete stored files or previous Studio runs.</p>",
      "Start fresh",
      async () => {
        await api("start", { fresh: true });
        setRecent([]);
        location.replace("/");
      },
    );
  if (k === "reset")
    return modal(
      "Start a fresh workspace?",
      "<p>This browser will switch to a new set of twelve submissions. Your existing decisions will no longer be visible in this session.</p>",
      "Start fresh",
      () => start({ fresh: true }),
    );
  if (k === "clear") {
    query.value = "";
    tab = 0;
    draw();
    return;
  }
  if (!record) return;
  const r = record,
    v = r.state;
  if (area.classList.contains("chatDesk") && canvasHandle(k, arg, code)) return;
  if (k === "reload") return start({}, true);
  if (k === "back") {
    draw(true, "");
    $('.open[data-file="' + r.id + '"]')?.focus({ preventScroll: true });
    return;
  }
  if (k === "review") return reviewForm();
  if (k === "reply")
    return modal(
      "Receive a sample reply",
      "<p>Match this incoming message from " +
        esc(r.contact) +
        " to " +
        esc(r.name) +
        ". Original files stay in history.</p>" +
        select("reply", "Scenario", r.replies),
      "Receive reply",
      receiveReply,
    );
  if (k === "sourceNote" && r.sourceReview && r.todo[actor]) {
    const first = actor === "sarah";
    return taskForm(
      first ? "Share review with Morgan" : "Record underwriting review",
      note(
        first
          ? "What did you verify? What still needs attention?"
          : "What did you conclude from the evidence?",
      ),
      first ? "Share with Morgan" : "Complete review",
      (b) =>
        act(
          first ? "source_handoff" : "source_reviewed",
          b,
          first ? "Review shared with Morgan." : "Review recorded.",
        ),
    );
  }
  if (k === "ask") return ask();
  if (k === "resolve") return resolve(arg);
  if (k === "replace")
    return taskForm(
      "Verify replacement",
      "<p>Review the new report against the original applicant and both coverage lines.</p>" +
        cite(r.replacement) +
        note("Reason for accepting the replacement"),
      "Accept replacement",
      (b) => act("replace", b, "Replacement verified."),
    );
  if (k === "split" && record.splitInstruction)
    return taskForm(
      "Allow separate reviews",
      "<p>Check the current broker instruction against the cited email. Explain why the carrier allows separate decisions.</p>" +
        cite(record.splitInstruction.email) +
        '<label class="field">Exact broker instruction<textarea readonly required name="excerpt">' +
        esc(splitText()) +
        "</textarea></label>" +
        note(
          "Basis for carrier permission",
          "Why can property and liability proceed separately?",
        ),
      "Approve separate handling",
      (b) => act("split", b, "Separate handling approved."),
    );
  if (k === "accept")
    return taskForm(
      "Accept referral",
      `<div class="reviewContext"><small>From ${esc(who(v.referrals[arg].actor))} · ${esc(label(arg))}</small><p>${esc(v.referrals[arg].details.reason)}</p>${v.review ? btn("reviewRecord", "Review details", "source", "ClipboardList") : ""}</div>
      <p>You’ll own this review. Morgan keeps the broker correspondence.</p>` +
        note("Acceptance note", "Which evidence or exception will you check?"),
      "Accept referral",
      (b) => act("accept", { ...b, line: arg }, "Referral accepted."),
    );
  if (k === "decision") return decision(arg, extra);
  if (k === "respond") return respond(arg);
  if (k === "audit") return audit(arg);
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("button");
  if (!b || busy) return;
  if (!data) return;
  const d = b.dataset;
  try {
    if (d.scope) {
      menu(false);
      if (d.scope === scope && !record && !query.value && tab === firstWorkTab(scope)) return;
      scope = d.scope;
      tab = firstWorkTab(scope);
      query.value = "";
      draw();
      (phone.matches ? $("#panel") : $("nav .active")).focus();
    } else if (d.file) {
      const fromScenario = !!b.closest("dialog");
      dialog.close();
      menu(false);
      if (fromScenario && !data.library.length && actor !== "sarah")
        await start({ actor: "sarah" });
      if (fromScenario || record?.id !== d.file) await openFile(d.file);
      else return;
      $("h1")?.focus({ preventScroll: true });
    } else if (d.tab != null && !record) {
      if (tab === +d.tab) return;
      tab = +d.tab;
      draw(false, "switchList");
      $(".tabs .active").focus({ preventScroll: true });
    } else if (d.do) await handle(d.do);
  } catch (err) {
    problem(err);
  }
});
query.oninput = () => {
  if (busy || !data) return;
  tab = 0;
  draw(false, "");
};
query.onkeydown = (e) => {
  if (e.key === "Enter") {
    menu(false);
    if (document.querySelectorAll(".open").length === 1) $(".open").click();
    else $(".open")?.focus();
  }
};
dialog.addEventListener("close", () => {
  if (!dialog.open) {
    dialog.replaceChildren();
  }
});
dialog.oncancel = (e) => {
  if (busy) e.preventDefault();
};
document.addEventListener("pointerdown", () =>
  document.body.classList.remove("keyboard"),
);
document.addEventListener("keydown", (e) => {
  document.body.classList.add("keyboard");
  if (busy || dialog.open) return;
  if (e.key === "Escape" && $(".chatDesk") && canvasEscape()) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    search();
  }
  if (e.key === "Escape") {
    if (query.value && e.target === query) return;
    if (shell.classList.contains("show")) {
      menu(false);
      $("#panel").focus();
    } else if (record) handle("back");
  }
});
phone.onchange = () => menu(false);
area.onscroll = () => area.classList.toggle("scrolled", area.scrollTop > 0);
document
  .querySelectorAll("[data-icon]")
  .forEach((e) => (e.innerHTML = icon(e.dataset.icon)));
if (!navigator.platform.includes("Mac")) $("kbd").textContent = "Ctrl K";
menu(false);
area.innerHTML = `<div class="wrap"><p class="line loadingFile">${brandStamp} Opening your workspace…</p></div>`;
const linkedFile = new URLSearchParams(location.search).get("file");
async function openWorkspace() {
  const invite = new URLSearchParams(location.hash.slice(1)).get("invite");
  if (invite) {
    history.replaceState(null, "", location.pathname + location.search);
    await api("access", {invite});
  }
  await start();
  if (data.pending) {
    const {id, kind, ref} = data.pending;
    busy = true;
    area.innerHTML = '<div class="wrap"><p class="line loadingFile">' + brandStamp +
      (kind === "reply" ? " Checking the broker reply…" : " Checking the evidence for your question…") + '</p></div>';
    try {
      await waitForTask(id);
    } finally {
      busy = false;
    }
    await start();
    await openFile(ref);
  }
}
openWorkspace()
  .then(() => {
    if (data.intake)
      return runSample(
        data.library.find((x) => x.id === data.intake.id) ||
          (data.intake.upload && { ...data.intake.upload, id: data.intake.id }),
        data.intake,
      );
    const id = linkedFile;
    if (record?.id === id) return;
    if (id && data.library.some((x) => x.id === id)) {
      history.replaceState(null, "", location.pathname);
      samplePicker(id);
    }
  })
  .catch(
    (e) =>
      (area.innerHTML =
        '<div class="wrap"><h2>Could not open workspace</h2><p>' +
        esc(e.message) +
        '</p><a href="/">Try again</a></div>'),
  );

phone.addEventListener("change", () => {
  if (data) contextualGuide();
});
