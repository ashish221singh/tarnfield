// The library contains examples. Only a completed SuperFlow execution creates a case.
let recentIntake,
  watchingIntake = false;
function intakeBanner() {
  if (query.value.trim()) return "";
  if (data.rehearsal) return `<section class="intakeBanner"><span class="intakeSeal">${icon("Mail")}</span>
    <div><strong>Offline rehearsal</strong><p>Sample documents and simulated mail. Chat searches the file. Recorded agent results are labeled.</p></div>
    <div class="intakeButtons">${btn("reset","Start fresh","soft")}</div></section>`;
  if (data.uploadOnly) return `<section class="intakeBanner"><span class="intakeSeal">${icon("Mail")}</span>
    <div><strong>Review a submission</strong><p>Use a test broker email and up to three documents.</p></div>
    <div class="intakeButtons">${btn("demo","Upload submission","primary")}</div></section>`;
  if (!data.library.length) return "";
  const empty = !data.items.length;
  const all = data.library.every((s) => data.items.some((x) => x.id === s.id));
  const status = data.items.find(
    (x) => x.id === recentIntake && x.todo.sarah && actor === "sarah",
  );
  const title = status
    ? status.name
    : all
      ? "All samples are in your workspace"
      : "Simulate a submission";
  const text = status
    ? status.credits_exhausted ? noAgentCredits
      : status.manual && status.partial_analysis
      ? "Some findings passed verification. Open the file to check the remaining evidence."
      : status.manual
      ? "No recommendation passed verification. Open the file to see why and review the original documents."
      : status.sourceReview
        ? "Source review ready. Check the documents and share your notes with Morgan."
        : "Live analysis complete. Sarah can now check the evidence."
    : all
      ? "Upload another submission or start fresh to repeat a sample."
      : "Choose a sample or upload synthetic documents. Tarnfield Agent will review them live.";
  return `<section class="intakeBanner" aria-label="Submission simulator">
    <span class="intakeSeal">${icon(status?.manual ? "ClipboardList" : status ? "Check" : "Mail")}</span>
    <div role="status"><strong>${esc(title)}</strong><p>${esc(text)}</p></div>
    <div class="intakeButtons">${empty ? "" : btn("reset", "Start fresh", "quiet")}
    ${btn("demo", all ? "View samples" : empty ? "Start a submission" : "Simulate submission", empty ? "primary" : "soft", all ? "Files" : "")}</div>
  </section>`;
}
function emptyInbox() {
  return `<section class="emptyInbox">
    <div class="inboxArt" aria-hidden="true"><span>${icon("FileText")}</span><span>${icon("Sheet")}</span><span>${icon("Mail")}</span></div>
    <h2>No submissions yet</h2>
    <p>${data.uploadOnly ? "Upload a test submission to begin." : "Start with a broker email and up to three documents. Only use test data."} Sarah reviews the findings first.</p>
    <div class="intakeStory"><span>${icon("Mail")}Broker email</span>${icon("ChevronRight")}<span>${brandStamp}Agent analysis</span>${icon("ChevronRight")}<span>${icon("ClipboardList")}Human review</span></div>
  </section>`;
}
function samplePicker(initial) {
  const added = new Set(data.items.map((x) => x.id)),
    samples = data.library;
  let selected =
    samples.find((x) => x.id === initial) ||
    samples.find((x) => !added.has(x.id)) ||
    samples[0];
  dialog.innerHTML = `<div class="libraryDialog">
    <header class="modalhead"><div class="sampleSeal" aria-hidden="true">${icon("Mail")}</div><div><h2 id="modal-title">Simulate a submission</h2><p>Choose a sample or upload a test email and attachments.</p></div>${btn("close", "", "icon", "X")}</header>
    <div class="sampleContent">
      <div class="sampleList">
      ${btn("ownSubmission", "Upload your own submission", "ownLaunch", "Files")}
        <label class="sampleSearch">${icon("Search")}<input type="search" placeholder="Find a scenario or insured" aria-label="Search scenarios"><output>${samples.length}</output></label>
        <div class="sampleScroll" role="group" aria-label="Sample submissions">
          ${each(samples, (s, i) => `<button type="button" data-sample="${esc(s.id)}"><span class="sampleNum">${added.has(s.id) ? '<span aria-label="In workspace" title="In workspace">' + icon("Check") + "</span>" : String(i + 1).padStart(2, "0")}</span><span>${esc(s.topic)}<small>${esc(s.name)}</small></span></button>`)}
          <p hidden>No matching samples. Try a different name or topic.</p>
        </div>
      </div>
      <div class="sampleDetail"></div>
    </div>
    <footer class="sampleFoot"></footer>
  </div>`;
  const root = $(".libraryDialog"),
    detail = $(".sampleDetail"),
    buttons = [...root.querySelectorAll("[data-sample]")];
  root
    .querySelector(".modalhead button")
    .setAttribute("aria-label", "Close samples");
  const select = (s, focus) => {
    selected = s;
    const present = added.has(s.id);
    buttons.forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.sample === s.id)),
    );
    detail.innerHTML = `<div class="samplePreview">
      ${btn("sampleList", "All samples", "quiet", "ChevronLeft")}
      <div class="sampleByline">${esc(s.id)} <span>·</span> Property &amp; general liability</div>
      <h3>${esc(s.name)}</h3>
      <section><h4>${esc(s.topic)}</h4><p>${esc(s.summary)}</p></section>
      <section class="samplePlan"><h4>What you’ll test</h4><p>${esc(s.path)}</p>
        <div class="sampleReply">${icon(s.reply ? "Mail" : "Info")}${s.reply ? "Broker follow-up available" : "Initial email only"}</div>
      </section>
      <details class="sampleMail">
        <summary><span aria-hidden="true">${esc(
          s.contact
            .split(/\s+/)
            .map((x) => x[0])
            .join("")
            .slice(0, 2),
        )}</span>
        <div><strong>${esc(s.contact)}</strong><small>${esc(s.agency)} · ${esc(date(s.received, true))} ET</small></div>
        <span class="readEmail">Read email</span>${icon("ChevronDown")}</summary>
        <p>${esc(s.message)}</p>
      </details>
      <div class="sampleFiles">${each(s.files, (f) => `<span>${icon(f.endsWith(".xlsx") ? "Sheet" : "FileText")}${esc(f)}</span>`)}</div>
    </div>`;
    detail.scrollTop = 0;
    detail.querySelector("details").ontoggle = (e) => {
      if (e.target.open)
        e.target.scrollIntoView({
          block: "nearest",
          behavior: still.matches ? "instant" : "smooth",
        });
    };
    $(".sampleFoot").innerHTML =
      `<div>${brandStamp}<div><strong>${present ? "Already in your workspace" : "Live analysis · Uses Studio credits"}</strong><small>${present ? "Continue where you left off." : "You’ll review the result as Sarah Mitchell."}</small></div></div>
    ${present ? `<button class="soft" data-file="${esc(s.id)}">Open submission</button>` : btn("sendSample", "Run live analysis", "primary")}`;
    if (focus && matchMedia("(max-width:720px)").matches) {
      root.classList.add("showDetail");
      detail.querySelector("button").focus({ preventScroll: true });
    }
  };
  const search = root.querySelector("input");
  search.oninput = () => {
    const term = search.value.trim().toLowerCase();
    const matches = samples.filter((s, i) => {
      const match = [
        s.id,
        s.name,
        s.contact,
        s.agency,
        s.topic,
        s.summary,
        s.path,
      ]
        .join(" ")
        .toLowerCase()
        .includes(term);
      buttons[i].hidden = !match;
      return match;
    });
    root.querySelector("output").textContent = matches.length;
    root.querySelector(".sampleScroll p").hidden = !!matches.length;
    root.querySelector(".sampleScroll").scrollTop = 0;
    root.classList.toggle("noSamples", !matches.length);
    if (matches.length && !matches.includes(selected))
      select(matches[0], false);
  };
  search.onkeydown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      root.querySelector("button[data-sample]:not([hidden])")?.click();
    }
  };
  root.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b || busy) return;
    if (b.dataset.sample)
      select(
        samples.find((x) => x.id === b.dataset.sample),
        true,
      );
    if (b.dataset.do === "sampleList") {
      root.classList.remove("showDetail");
      root.querySelector("[aria-pressed=true]").focus();
    }
    if (b.dataset.do === "ownSubmission") return ownSubmission(selected.id);
    if (b.dataset.do === "sendSample") runSample(selected);
  };
  select(selected, !!initial);
  if (!dialog.open) dialog.showModal();
  root
    .querySelector("[aria-pressed=true]")
    .scrollIntoView({ block: "nearest" });
}
const intakeSteps = [
  [
    "receive",
    "Broker email",
    "Opening the broker’s email",
    "I’m matching the original message to its attachments.",
  ],
  [
    "prepare",
    "Documents",
    "Preparing the evidence",
    "I’m extracting the pages and schedule values for the underwriting checks.",
  ],
  [
    "running",
    "Analysis",
    "Reading the submission",
    "The Reader compares the request, values and claims. If the evidence checks pass, the Preparer drafts a brief with sources.",
  ],
  [
    "validate",
    "Review",
    "Checking the findings",
    "I’m checking the references against the original evidence before handing the file to Sarah.",
  ],
];
function showIntake(s, stage, partial = false, noCredits = false) {
  if (["reviewing","correcting","rechecking","recording"].includes(stage)) stage = "validate";
  if (!$(".intakeRun")) {
    dialog.innerHTML = `<div class="intakeRun">
    <header><span>${icon("Mail")}${esc(s.id)}</span><span>${s.files.length} attachment${s.files.length === 1 ? "" : "s"}</span></header>
    <div class="flowArt" aria-hidden="true">
      <div class="flowStack">${each(s.files.slice(0, 3), (f) => `<span>${icon(f.endsWith(".xlsx") ? "Sheet" : "FileText")}</span>`)}</div>
      <i></i><div class="flowMark">${brandStamp}</div><i></i>
      <div class="flowPaper"><b></b><b></b><b></b>${icon("Check")}</div>
    </div>
    <div role="status" aria-atomic="true"><small>Tarnfield Agent</small><h2 id="modal-title"></h2><strong>${esc(s.name)}</strong><p></p></div>
    <ol>${each(intakeSteps, ([id, name]) => `<li data-phase="${id}"><i></i>${name}</li>`)}</ol>
    </div>`;
    if (!dialog.open) dialog.showModal();
  }
  const root = $(".intakeRun");
  const done = stage === "done" || stage === "manual";
  const index = done
    ? intakeSteps.length
    : intakeSteps.findIndex(([key]) => key === stage);
  if (index < 0 || index <= Number(root.dataset.index ?? -1)) return;
  root.dataset.index = index;
  root.dataset.stage = stage;
  root.classList.toggle("complete", done);
  if (stage === "manual") root.querySelector(".flowPaper").innerHTML = icon("ClipboardList");
  root.querySelectorAll("li").forEach((el, i) => {
    if (stage === "manual" && i === intakeSteps.length - 1) {
      el.className = "active";
      el.setAttribute("aria-current", "step");
      el.querySelector("i").innerHTML = icon("ClipboardList");
      return;
    }
    el.className = i < index ? "finished" : i === index ? "active" : "";
    if (i === index) el.setAttribute("aria-current", "step");
    else el.removeAttribute("aria-current");
    el.querySelector("i").innerHTML = i < index ? icon("Check") : i + 1;
  });
  root.querySelector("h2").textContent = done
    ? stage === "manual"
      ? "Manual review needed"
      : "Ready for Sarah’s review"
    : intakeSteps[index][2];
  root.querySelector("p").textContent = noCredits ? noAgentCredits : done
    ? stage === "manual"
      ? partial
        ? "Some findings passed verification. Review the original evidence before deciding."
        : "No recommendation passed verification. Open the submission to see why and check the original evidence."
      : "I’ve added the brief and its sources to My work."
    : intakeSteps[index][3];
}
async function runSample(sample, resumed = null, upload = null) {
  if (watchingIntake || !sample) return;
  busy = watchingIntake = true;
  showIntake(sample, resumed?.stage || "receive");
  let polling = false;
  async function poll() {
    if (polling || !watchingIntake) return;
    polling = true;
    try {
      const { intake, failed, error } = await api("intake");
      if (!watchingIntake) return;
      if (intake && (upload || intake.id === sample.id))
        showIntake(sample, intake.stage);
      else if (resumed && failed === sample.id && error) fail(new Error(error));
      else if (resumed) await finish();
    } catch (e) {
      if (resumed) fail(e);
    } finally {
      polling = false;
    }
  }
  const timer = setInterval(poll, 800);
  async function finish() {
    clearInterval(timer);
    const queue = await api("start", { actor: "sarah" });
    const result = queue.items.find((r) => r.id === sample.id);
    if (!result)
      throw Error(
        "No completed result was found. Check Studio before running the sample again.",
      );
    showIntake(sample, result.manual ? "manual" : "done", result.partial_analysis, result.credits_exhausted);
    if (!still.matches)
      await new Promise((resolve) => setTimeout(resolve, 1150));
    setup(queue);
    recentIntake = sample.id;
    scope = "My work";
    tab = 0;
    query.value = "";
    offset = 0;
    dialog.close();
    menu(false);
    draw();
    const row = $('.open[data-file="' + sample.id + '"]');
    if (document.body.classList.contains("keyboard"))
      row?.focus({ preventScroll: true });
    row?.closest(".workRow")?.scrollIntoView({ block: "nearest" });
    watchingIntake = busy = false;
  }
  function fail(e) {
    clearInterval(timer);
    watchingIntake = busy = false;
    if (upload) return upload.restore(e.message);
    if (e.message === noAgentCredits)
      return modal("Analysis unavailable", `<p>${esc(e.message)}</p><div class="actions">${btn("close", "Close", "soft")}</div>`);
    modal(
      "Check the submission",
      `<p>${esc(sample.name)}</p><p>${esc(e.message)}</p><div class="actions">${btn("close", "Close", "quiet")}${btn("reloadQueue", "Refresh workspace", "soft")}</div>`,
    );
  }
  if (resumed) return;
  try {
    if (upload) sample.id = (await api("upload", upload.payload)).id;
    else await api("intake", { sample: sample.id });
    await finish();
  } catch (e) {
    fail(e);
  }
}

function ownSubmission(previous) {
  const errorSlot = (name) =>
    `<small class="ownError" id="upload-${name}" aria-live="polite"></small>`;
  dialog.innerHTML = `<form class="libraryDialog ownSubmission" novalidate>
   <header class="modalhead"><div class="sampleSeal">${icon("Files")}</div>
     <div><h2 id="modal-title" tabindex="-1">Upload your own submission</h2><p>Commercial property or general liability</p></div>
     ${btn("close", "", "icon", "X")}
   </header>
   <div class="ownBody">
     <div class="ownPair">
       <div class="ownField"><label for="insured-name">Insured business</label>
         <input id="insured-name" name="applicant" required minlength="2" maxlength="120" placeholder="Legal business name">
         ${errorSlot("applicant")}</div>
       <div class="ownField"><label for="broker-address">Broker email address</label>
         <input id="broker-address" name="email" type="email" required maxlength="160" placeholder="broker@agency.example">
         ${errorSlot("email")}</div>
     </div>
     <div class="ownField"><label for="broker-message">Broker’s message</label>
       <textarea id="broker-message" rows="4" name="body" required minlength="12" maxlength="6000" placeholder="Paste the request, coverage dates and any special instructions."></textarea>
       ${errorSlot("body")}</div>
     <div class="ownField">
       <div class="ownCaption">Attachments <output aria-live="polite">0 of 3</output></div>
       <label class="ownDrop">
         <input name="picker" type="file" accept=".pdf,.xlsx" multiple aria-label="Choose documents" aria-describedby="upload-types">
         <span class="ownChoose">${icon("Files")}<b>Choose files</b> or drop them here</span>
         <span id="upload-types"><span>Searchable PDF up to 16 pages</span><span>Single-sheet XLSX with values only</span><span>3 MB per file</span></span>
       </label>
       <div class="ownFiles"></div>${errorSlot("picker")}
     </div>
     <div class="ownScope">${icon("Info")}<span>Unrecognized layouts allow source review only. Pricing and coverage decisions stay disabled.</span></div>
     <div class="ownField"><label class="ownConsent check"><input type="checkbox" name="consent" value="test" required>
       <span>I can share this synthetic or de-identified test email and extracted text with Lyzr.<small>This workspace stores the files. No email will be sent.</small></span></label>
       ${errorSlot("consent")}</div>
     <div class="ownError" role="alert" tabindex="-1"></div>
   </div>
   <footer class="sampleFoot">${data.uploadOnly ? btn("close","Cancel","quiet") : btn("backSamples", "Samples", "quiet", "ChevronLeft")}<div><small>Uses Studio credits</small><button class="primary" type="submit">Run live analysis</button></div></footer>
  </form>`;
  const form = dialog.querySelector("form"),
    { picker, applicant, email, body, consent } = form.elements,
    drop = form.querySelector(".ownDrop"),
    alert = form.querySelector("[role=alert]");
  form
    .querySelector(".modalhead button")
    .setAttribute("aria-label", "Close upload");
  if (!data.uploadOnly) form.querySelector("[data-do=backSamples]").onclick = () =>
    samplePicker(previous);
  const files = [];
  const checks = new Map([
    [
      applicant,
      () =>
        applicant.value.trim().length < 2 || /[|<>]|=\?/.test(applicant.value)
          ? "Enter the insured’s legal business name."
          : "",
    ],
    [
      email,
      () =>
        email.value &&
        email.validity.valid &&
        /^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i.test(email.value) &&
        !email.value.includes("..")
          ? ""
          : "Enter a valid broker email address.",
    ],
    [
      body,
      () =>
        body.value.trim().length < 12
          ? "Add the broker’s request in at least 12 characters."
          : "",
    ],
    [picker, () => (files.length ? "" : "Add at least one PDF or XLSX file.")],
    [
      consent,
      () =>
        consent.checked ? "" : "Confirm that you can share this test data.",
    ],
  ]);
  function fieldError(input, message) {
    const error = form.querySelector("#upload-" + input.name);
    error.textContent = message;
    const ids = [
      input === picker ? "upload-types" : "",
      message ? error.id : "",
    ].filter(Boolean);
    if (ids.length) input.setAttribute("aria-describedby", ids.join(" "));
    else input.removeAttribute("aria-describedby");
    if (message) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
  }
  function reveal(input) {
    const field = input.closest(".ownField");
    const target =
      drop.hidden && input === picker ? field.querySelector("button") : input;
    target.focus({ preventScroll: true });
    field.scrollIntoView({ block: "nearest" });
  }
  form.oninput = ({ target }) => {
    alert.textContent = "";
    const check = checks.get(target);
    if (check && target.hasAttribute("aria-invalid") && !check())
      fieldError(target, "");
  };
  function issue(message) {
    fieldError(picker, message);
    reveal(picker);
  }
  function renderFiles() {
    alert.textContent = "";
    fieldError(picker, "");
    form.querySelector("output").textContent = files.length + " of 3";
    drop.hidden = files.length === 3;
    form.querySelector(".ownFiles").innerHTML = each(
      files,
      (f, i) =>
        `<div>${icon(/xlsx$/i.test(f.name) ? "Sheet" : "FileText")}<span>${esc(f.name)}</span><button type="button" class="icon" data-remove="${i}" aria-label="Remove ${esc(f.name)}">${icon("X")}</button></div>`,
    );
  }
  function add(list) {
    const batch = Array.from(list);
    if (files.length + batch.length > 3)
      return issue("Choose up to three documents.");
    if (
      batch.some(
        (f) =>
          !f.size || f.size > 3 * 1024 * 1024 || !/\.(pdf|xlsx)$/i.test(f.name),
      )
    )
      return issue("Use nonempty PDF or XLSX files up to 3 MB each.");
    if (
      new Set([...files, ...batch].map((f) => f.name.toLowerCase())).size !==
      files.length + batch.length
    )
      return issue("Each file needs a different name.");
    files.push(...batch);
    renderFiles();
    form.querySelector(".ownFiles").scrollIntoView({ block: "nearest" });
  }
  picker.onchange = () => {
    add(picker.files);
    picker.value = "";
  };
  form.ondragover = (e) => {
    e.preventDefault();
    drop.classList.add("over");
  };
  form.ondragleave = () => drop.classList.remove("over");
  form.ondrop = (e) => {
    e.preventDefault();
    form.ondragleave();
    add(e.dataTransfer.files);
  };
  form.querySelector(".ownFiles").onclick = (e) => {
    const b = e.target.closest("[data-remove]");
    if (!b) return;
    files.splice(Number(b.dataset.remove), 1);
    renderFiles();
    picker.focus();
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    alert.textContent = "";
    let first;
    for (const [input, check] of checks) {
      const message = check();
      fieldError(input, message);
      if (message) first ??= input;
    }
    if (first) return reveal(first);
    const payload = new FormData(form);
    payload.delete("picker");
    files.forEach((f) => payload.append("documents", f));
    runSample(
      {
        name: payload.get("applicant"),
        id: "Your submission",
        files: files.map((f) => f.name),
      },
      null,
      {
        payload,
        restore(message) {
          dialog.replaceChildren(form);
          alert.textContent = message;
          alert.focus();
        },
      },
    );
  };
  if (!dialog.open) dialog.showModal();
  form.querySelector("h2").focus({ preventScroll: true });
}
