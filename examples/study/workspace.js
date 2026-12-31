// Design preview. Editorial review prompts are illustrative, never used as agent output or business rules.
const prompts = {
  "RWB-841": [
    1,
    "Check missing location",
    "Wed, noon",
    "Warehouse",
    "values.xlsx",
    "The application lists five sites. Two buildings share the Dayton address, leaving four sites on the schedule. The $18.5M subtotal excludes Canton. Confirm the full schedule and who contracts with installers.",
  ],
  "NCP-204": [
    0,
    "Verify both sites",
    "Wed, 4 PM",
    "Building2",
    "values.xlsx",
    "Compare both addresses with the application. Confirm the installation arrangements and the requested February start date.",
  ],
  "RWB-906": [
    1,
    "Request loss history",
    "Thu morning",
    "Boxes",
    "application.pdf",
    "The broker says the incumbent has been asked for the report. Check when to expect it and keep both lines open.",
  ],
  "BAS-390": [
    2,
    "Review manufacturing",
    "Fri, noon",
    "Factory",
    "application.pdf",
    "The application describes on-site upholstery work in Akron. Check the operations against the appetite guide. The broker requests separate reviews.",
  ],
  "NCP-207": [
    1,
    "Check report date",
    "This week",
    "Store",
    "loss-history.pdf",
    "The September 14 report was received on December 14, 91 days later. Check for updated loss history covering both lines.",
  ],
  "BAS-402": [
    1,
    "Resolve installer conflict",
    "Wed, 11 AM",
    "Building2",
    "application.pdf",
    "The broker says Brookfield hires the installer. The application says customers contract directly. Check both sources before asking for clarification.",
  ],
  "ME-110": [
    1,
    "Inspect unreadable page",
    "",
    "Warehouse",
    "experience.pdf",
    "The liability history continues on page 2. Inspect the original before treating the absence of readable text as missing claims.",
  ],
  "ME-112": [
    1,
    "Replace damaged report",
    "",
    "Factory",
    "experience.pdf",
    "The attachment cannot be read. Review the liability limits on the application while the carrier confirms the claim status.",
  ],
  "ME-115": [
    2,
    "Check workshop use",
    "",
    "Store",
    "request.pdf",
    "The broker says manufacturing stopped. The Newark site is still listed as a workshop. Check the current use and requested scope.",
  ],
  "NCP-215": [
    0,
    "Verify property values",
    "Today",
    "Building2",
    "values.xlsx",
    "Compare building and contents amounts on the Toledo schedule. Confirm the total and the package request before handoff.",
  ],
  "RWB-925": [
    2,
    "Check quote authority",
    "",
    "Warehouse",
    "values.xlsx",
    "The two sites total $51 million, above the senior quote limit. Verify the values before an underwriter considers referral.",
  ],
  "BAS-417": [
    2,
    "Review subcontracting",
    "",
    "BriefcaseBusiness",
    "application.pdf",
    "The insured signs the contract and invoices for fitting. Compare those responsibilities with the installation exception in the guide.",
  ],
};
const $ = (s) => document.querySelector(s),
  icon = (name) => glyphs[name],
  esc = (s) =>
    String(s)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
const rows = samples.map((r, i) => {
  const [type, action, due, logo, source, note] = prompts[r.id];
  return { ...r, type, action, due, logo, source, note, tint: i % 5 };
});
const shell = $("#shell"),
  area = $(".scroll"),
  query = $("#query"),
  narrow = matchMedia("(max-width:900px)");
function clock(time) {
  const [h, m] = time.split(":");
  return (Number(h) % 12 || 12) + ":" + m + (Number(h) < 12 ? " AM" : " PM");
}
const categories = ["All", "Clarifications", "Risk checks", "Routine"];
const agencies = [...new Set(rows.map((r) => r.agency))].sort();
// Illustrative workload for Sarah in the offline study. Never used for permissions.
const mine = new Set([
  "RWB-841", "NCP-204", "RWB-906", "BAS-390",
  "BAS-402", "ME-110", "ME-112", "NCP-215",
]);
const stars = new Set(), recent = [];
const filters = ["Due today", "Starred", ...agencies];
let scope = "My work",
  filter = "",
  tab = 0,
  order = 0,
  active = null,
  offset = 0,
  compact = false;
document
  .querySelectorAll("[data-icon]")
  .forEach((e) => (e.innerHTML = icon(e.dataset.icon)));
if (!navigator.platform.includes("Mac")) $("kbd").textContent = "Ctrl K";
function match(r, filter) {
  if (filter === "Starred") return stars.has(r.id);
  if (filter === "Due today") return r.due === "Today";
  return !filter || r.agency === filter;
}
function category(r, i) {
  return !i || r.type === [0, 1, 2, 0][i];
}
function destination() {
  return query.value.trim() ? "Search results" : scope;
}
function list() {
  const term = query.value.trim().toLowerCase();
  const subset = rows.filter(
    (r) =>
      (term || scope === "All submissions" || mine.has(r.id)) &&
      match(r, filter) &&
      [r.name, r.id, r.contact, r.agency, r.action]
        .join(" ")
        .toLowerCase()
        .includes(term),
  );
  const filtered = subset.filter((r) => category(r, tab));
  if (order === 1) filtered.reverse();
  if (order === 2) filtered.sort((a, b) => a.name.localeCompare(b.name));
  return { subset, filtered };
}
function side() {
  const link = (key, img, count = "") => {
    const current = !active && destination() === key;
    return `<button data-scope="${key}" title="${key}" ${current ? 'class="active" aria-current="page"' : ""}>${icon(img)}<span>${key}</span>${count ? `<small>${count}</small>` : ""}</button>`;
  };
  $("nav").innerHTML =
    link("My work", "Inbox", rows.filter(r => mine.has(r.id)).length) +
    link("All submissions", "Files") +
    (recent.length ? "<h3>Recent</h3>" : "") +
    recent.map(r =>
      `<button data-file="${r.id}" title="${esc(r.name)}" ${active === r ? 'class="active" aria-current="page"' : ""}>${icon("FileText")}<span>${esc(r.name)}</span></button>`
    ).join("");
}
function pin(r) {
  return `<button class="icon star" data-star="${r.id}" aria-label="Star ${r.name}" title="Star submission" aria-pressed="${stars.has(r.id)}">${icon("Star")}</button>`;
}
// A tall review column must remain fully reachable on short screens.
function pinReview() {
  const review = $(".review");
  if (review)
    review.classList.toggle(
      "fits",
      review.offsetHeight + 48 <= area.clientHeight,
    );
}
const sizes = new ResizeObserver(pinReview);
function draw() {
  sizes.disconnect();
  const { filtered, subset } = list(),
    sorts = ["Oldest first", "Newest first", "Name A–Z"];
  side();
  $(".trail").replaceChildren();
  document.title = destination() + " · Tarnfield";
  area.innerHTML = `<div class="wrap">
 <div class="listTitle"><h1>${destination()}</h1><div class="tools"><label class="sort">${icon("ArrowUpDown")}${sorts[order]}<select aria-label="Sort submissions">${sorts.map((s, i) => `<option value="${i}" ${i === order ? "selected" : ""}>${s}</option>`).join("")}</select>${icon("ChevronDown")}</label>
 <label class="sort filter" title="Filter submissions">${icon("ListFilter")}<select aria-label="Filter submissions"><option value="">No filter</option>${filters.map(f => `<option ${f === filter ? "selected" : ""}>${esc(f)}</option>`).join("")}</select></label>
 <button class="control icon" title="Compact rows" aria-label="Compact rows" aria-pressed="${compact}" data-do="density">${icon("Settings2")}</button></div></div>
 ${query.value.trim() ? `<button class="chip" data-do="clearQuery" aria-label="Clear search for ${esc(query.value.trim())}">${esc(query.value.trim())}${icon("X")}</button>` : ""}
 ${filter ? `<button class="chip" data-do="clearFilter" aria-label="Remove ${esc(filter)} filter">${esc(filter)}${icon("X")}</button>` : ""}
 <div class="tabs">${categories.map((c, i) => `<button data-tab="${i}" class="${tab === i ? "active" : ""}" aria-pressed="${tab === i}">${c}<span class="count">${subset.filter((r) => category(r, i)).length}</span></button>`).join("")}</div>
 <div class="grid head"><div>Insured &amp; broker</div><div>Review task</div><div>Reply due</div><div>Received</div></div>
 <div role="list" aria-label="Submissions">${filtered
   .map(
     (r) => `<div class="grid item" role="listitem">
 <div class="company"><span class="tile" data-tint="${r.tint}">${icon(r.logo)}</span><span><button class="open" data-file="${r.id}">${r.name}</button><small>${r.agency}</small></span></div>
 <div class="task"><i class="dot" data-type="${r.type}"></i>${r.action}</div>
 <div class="when ${r.due ? "" : "muted"}">${r.due || "—"}</div><div class="time">${clock(r.time)}</div>${pin(r)}</div>`,
   )
   .join("")}</div>
 ${!filtered.length ? `<div class="empty"><h2>${filter === "Starred" && !stars.size ? "No starred submissions" : "No matching submissions"}</h2><button data-scope="All submissions">View all submissions</button></div>` : ""}
 <div class="bottom"><span aria-live="polite">${filtered.length} submission${filtered.length === 1 ? "" : "s"} · Eastern time</span><span>Sample files · Read-only preview</span></div></div>`;
}
function renderDoc(d) {
  const head = `<div class="docHead"><div class="line">${icon(d.cells ? "Sheet" : "FileText")}${esc(d.file)}</div>${d.damaged ? "" : `<a class="line" href="../samples-v4/${active.id}/${encodeURIComponent(d.file)}" target="_blank" rel="noopener">Original ${icon("ArrowUpRight")}</a>`}</div>`;
  if (d.damaged)
    return (
      head +
      '<div class="sheet"><p class="alert">This report is damaged. Request a readable copy before reviewing the claims history.</p></div>'
    );
  if (!d.cells) {
    const pages = [...Object.keys(d.pages), ...(d.manual_pages || [])].sort(
      (a, b) => a - b,
    );
    return (
      head +
      pages
        .map(
          (n) =>
            `<div class="sheet"><small>Extracted text · Page ${n} of ${pages.length}</small>${d.pages[n] ? `<pre>${esc(d.pages[n])}</pre>` : '<p class="alert">No readable text on this page. Check the original PDF.</p>'}</div>`,
        )
        .join("")
    );
  }
  const c = d.cells,
    cols = Object.keys(c)
      .filter((k) => /^[A-Z]2$/.test(k))
      .map((k) => k[0]),
    address = cols.find((k) => c[k + 2] === "Address");
  return (
    head +
    Object.keys(c)
      .filter((k) => k.startsWith(address) && Number(k.slice(1)) > 2)
      .map((k) => {
        const n = k.slice(1);
        return `<div class="sheet"><small>${esc(d.sheet)} · Row ${n}</small><h3>${esc(c[k])}</h3><dl>${cols
          .filter((col) => col !== address)
          .map((col) => {
            const val = c[col + n],
              field = c[col + 2];
            return `<dt>${esc(field)}</dt><dd>${val == null ? "Missing" : field.includes("USD") && typeof val === "number" ? "$" + val.toLocaleString("en-US") : esc(val)}</dd>`;
          })
          .join("")}</dl></div>`;
      })
      .join("")
  );
}
function file(id) {
  const r = rows.find((item) => item.id === id);
  if (!active) offset = area.scrollTop;
  active = r;
  if (recent.includes(r)) recent.splice(recent.indexOf(r), 1);
  recent.unshift(r);
  recent.splice(4);
  document.title = r.name + " · Tarnfield";
  const a = list().filtered,
    i = a.indexOf(r);
  side();
  $(".trail").innerHTML =
    `<button data-do="return" class="line">${icon("ArrowLeft")}${destination()}</button>${icon("ChevronRight")}<span>${r.id}</span>`;
  area.innerHTML = `<div class="wrap"><div class="fileHead"><div><h1 tabindex="-1">${r.name}</h1><small>Property &amp; general liability &nbsp; · &nbsp; ${r.id} &nbsp; · &nbsp; ${clock(r.time)} ET</small></div>
 <div class="line">${pin(r)}${i < 0 ? "" : `<button class="icon" aria-label="Previous file" data-file="${a[i - 1]?.id}" ${i ? "" : "disabled"}>${icon("ChevronLeft")}</button><span>${i + 1} of ${a.length}</span><button class="icon" aria-label="Next file" data-file="${a[i + 1]?.id}" ${a[i + 1] ? "" : "disabled"}>${icon("ChevronRight")}</button>`}</div></div>
 <div class="sections"><div class="review"><div class="task"><i class="dot" data-type="${r.type}"></i>${["Routine review", "Clarification", "Risk check"][r.type]}</div>
 <h2 class="reviewTitle">${r.action}</h2><p>${r.note}</p>
 <div class="message"><h3>Broker email</h3><div class="sender"><div class="avatar">${r.contact
   .split(" ")
   .map((s) => s[0])
   .join(
     "",
   )}</div><div><strong>${r.contact}</strong><small>${r.agency}</small></div></div><p>${esc(r.body)}</p>
 <div class="picks">${r.docs.map((d, j) => `<button class="control" data-doc="${j}" aria-pressed="${d.file === r.source}">${icon(d.cells ? "Sheet" : "FileText")}${esc(d.file)}</button>`).join("")}</div></div></div>
 <div class="doc" aria-live="polite">${renderDoc(r.docs.find((d) => d.file === r.source))}</div></div><div class="bottom">Sample file · Illustrative review task · Read-only preview</div></div>`;
  sizes.disconnect();
  sizes.observe(area);
  sizes.observe($(".review"));
  pinReview();
  area.scrollTop = 0;
  $("h1").focus({ preventScroll: true });
}
function back() {
  const id = active.id;
  active = null;
  draw();
  area.scrollTop = offset;
  (
    $('.open[data-file="' + id + '"]') ||
    $(narrow.matches ? "#panel" : "#railToggle")
  ).focus({
    preventScroll: true,
  });
}
function menu(show) {
  shell.classList.toggle("show", show);
  $("main").inert = show;
  $("#panel").setAttribute("aria-expanded", String(show));
  const expanded = !shell.classList.contains("hide");
  const toggle = $("#railToggle");
  toggle.setAttribute("aria-expanded", String(expanded));
  toggle.title = expanded ? "Collapse sidebar" : "Expand sidebar";
  toggle.setAttribute("aria-label", toggle.title);
}
function focusSearch() {
  shell.classList.remove("hide");
  menu(narrow.matches);
  query.focus();
  query.select();
}
function reset() {
  active = null;
  draw();
  area.scrollTop = 0;
}
narrow.onchange = () => menu(false);
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  const d = b.dataset;
  if (d.do === "search") return focusSearch();
  if (d.do === "panel") {
    if (narrow.matches) {
      menu(!shell.classList.contains("show"));
      (shell.classList.contains("show") ? query : $("#panel")).focus();
    } else {
      shell.classList.toggle("hide");
      menu(false);
    }
    return;
  }
  if (d.scope || d.file) menu(false);
  if (d.scope) {
    scope = d.scope;
    query.value = "";
    filter = "";
    tab = 0;
    reset();
    (narrow.matches ? $("#panel") : $("nav .active")).focus();
  }
  if (d.do === "clearQuery" || d.do === "clearFilter") {
    if (d.do === "clearQuery") query.value = "";
    else filter = "";
    tab = 0;
    reset();
    $(".filter select").focus();
  }
  if (d.file) file(d.file);
  if (d.do === "return") back();
  if (d.do === "density") {
    compact = !compact;
    shell.classList.toggle("compact", compact);
    b.setAttribute("aria-pressed", compact);
  }
  if (d.tab != null) {
    tab = Number(d.tab);
    reset();
    $(".tabs .active").focus({ preventScroll: true });
  }
  if (d.star) {
    if (stars.has(d.star)) stars.delete(d.star);
    else stars.add(d.star);
    b.setAttribute("aria-pressed", stars.has(d.star));
    side();
    if (filter === "Starred" && !active) draw();
    if (filter === "Starred" && active && !stars.has(d.star)) back();
  }
  if (d.doc != null) {
    document
      .querySelectorAll("[data-doc]")
      .forEach((el) => el.setAttribute("aria-pressed", el === b));
    $(".doc").innerHTML = renderDoc(active.docs[Number(d.doc)]);
    if (
      matchMedia("(max-width:990px)").matches ||
      $(".doc").getBoundingClientRect().top < area.getBoundingClientRect().top
    ) {
      const top =
        $(".doc").getBoundingClientRect().top -
        area.getBoundingClientRect().top;
      area.scrollTop += top - 16;
    }
  }
});
query.oninput = () => {
  filter = "";
  tab = 0;
  reset();
};
query.onkeydown = (e) => {
  if (e.key === "Enter") {
    menu(false);
    if (document.querySelectorAll(".open").length === 1) $(".open").click();
    else ($(".open") || $('[data-do="clearQuery"]') || $("#panel")).focus();
  }
};
document.addEventListener("change", (e) => {
  if (e.target.matches("select")) {
    const isFilter = e.target.closest(".filter");
    if (isFilter) {
      filter = e.target.value;
      tab = 0;
    } else order = Number(e.target.value);
    reset();
    $(isFilter ? ".filter select" : ".sort select").focus();
  }
});
document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    focusSearch();
  }
  if (e.key === "Escape") {
    if (e.target === query && query.value) return;
    if (shell.classList.contains("show")) {
      menu(false);
      $("#panel").focus();
    } else if (active) back();
  }
});
area.onscroll = () => area.classList.toggle("scrolled", area.scrollTop > 0);
menu(false);
draw();
