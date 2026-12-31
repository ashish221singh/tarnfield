// Source viewers retain the original reference on each page and spreadsheet row.
function caseFileTitle(d) {
  const sheet = d.evidence?.sheet;
  const type = sheet ? d.evidence.sheet : "PDF";
  return `<div class="documentHead"><i class="${sheet ? "greenFile" : "redFile"}">${icon(sheet ? "Sheet" : "FileText")}</i>
    <div><h3>${esc(d.filename)}</h3><small>${esc(type)} · Revision ${d.rev}</small></div>
    <a href="/api/files/${record.id}/document/${d.rev}/${d.ordinal}" target="_blank" rel="noopener" aria-label="${record.uploaded ? "Download" : "Open"} original ${esc(d.filename)}">${record.uploaded ? "Download" : "Open"} original</a></div>`;
}
function scheduleView(d) {
  const s = record.checks.schedules[d.key];
  if (!s)
    return '<p class="warning">Open the original to inspect this spreadsheet.</p>';
  const group = new Map();
  for (const b of s.rows) {
    if (!group.has(b.address)) group.set(b.address, []);
    group.get(b.address).push(b);
  }
  const total = (rows) =>
    rows.some((b) => b.building_usd == null || b.contents_usd == null)
      ? null
      : rows.reduce(
          (n, b) => n + Number(b.building_usd) + Number(b.contents_usd),
          0,
        );
  const heading = `<div class="scheduleSummary">
    <div><small>Schedule subtotal</small><strong>${currency(s.subtotal_usd)}</strong></div>
    <span>${s.sites} ${s.sites === 1 ? "site" : "sites"} · ${s.buildings} ${s.buildings === 1 ? "building" : "buildings"}</span></div>`;
  const diff = s.city_differences.length
    ? `<p class="scheduleAlert">${icon("CircleAlert")}<span>Check against application · ${esc(s.city_differences.join(", "))}</span></p>`
    : "";
  return (
    heading +
    diff +
    `<div class="siteList">${each([...group], ([address, rows]) => {
      const [street, ...city] = address.split(", ");
      return `<details class="siteGroup"><summary><span><strong>${esc(street)}</strong><small>${esc(city.join(", "))}${city.length ? " · " : ""}${rows.length} ${rows.length === 1 ? "building" : "buildings"}</small></span><b>${currency(total(rows))}${total(rows) !== null && s.subtotal_usd > 0 ? `<meter aria-label="Share of schedule subtotal" min="0" max="${Number(s.subtotal_usd)}" value="${total(rows)}"></meter>` : ""}</b>${icon("ChevronDown")}</summary>
      ${each(
        rows,
        (b) => `<section class="rowDetail" data-ref="${esc(b.source)}">
      <div class="between"><strong>Building ${esc(b.building)}</strong><small>${esc(b.source.split("!").at(-1))}</small></div>
      <dl>${each(
        [
          ["Building value", currency(b.building_usd)],
          ["Contents", currency(b.contents_usd)],
          ["Construction", b.construction],
          ["Sprinklers", b.sprinklered],
        ],
        ([k, v]) =>
          `<div><dt>${k}</dt><dd>${esc(v ?? "Unconfirmed")}</dd></div>`,
      )}</dl></section>`,
      )}
      </details>`;
    })}</div>`
  );
}
// Preserve unfamiliar layouts as extracted text. No generated interpretation.
const exhibitFields =
  /^(Requested term|Operations|Projected annual sales|Coverage requested|Owned warehouse sites|Storage|Valuation requested|Basis|Limits|Products & completed work|Installation or service|Prior losses|Issue date|Valuation date|Coverage period|Claim|Paid \/ outstanding|Incurred|Other claims)\s+(.+)$/i;
function exhibitLine(raw) {
  const line = raw.trim();
  const section = line.match(/^(\d{2})\s+([A-Z &/]+)$/);
  if (section) return `<h4><span>${section[1]}</span>${esc(section[2])}</h4>`;
  const pair = line.match(exhibitFields);
  if (pair)
    return `<div class="exhibitPair"><small>${esc(pair[1])}</small><div>${esc(pair[2])}</div></div>`;
  return `<div class="exhibitLine">${esc(raw)}</div>`;
}
// Keep page references and the source wording intact, including unexpected lines.
function readPage(text) {
  if (record.sourceReview)
    return '<div class="sourceTranscript">' + esc(text) + "</div>";
  const lines = text.trim().split(/\r?\n/);
  if (!lines[0]) return "";
  const placement = /^.+\s+\/\s+COMMERCIAL PLACEMENTS/.test(lines[0]);
  const experience = /^.+\s+\/\s+Experience report/.test(lines[0]);
  const exhibit = /^\d{2}\s+[A-Z &/]+$/m.test(text);

  const clean = (s) => esc(s.trim().replace(/\s{2,}/g, " "));
  const title = (s) => `<h4 class="extractHeading">${clean(s)}</h4>`;
  const row = (k, v) =>
    `<div class="extractRow"><span>${clean(k)}</span><strong>${clean(v)}</strong></div>`;
  const paragraph = (s) => `<p>${clean(s)}</p>`;
  if (/^COMMERCIAL LINES\s+\/\s+SUPPLEMENTAL INFORMATION/.test(lines[0])) {
    const sections = lines
      .slice(3)
      .join("\n")
      .split(
        /^(Operations and revenue|Premises and occupancy|Protection and maintenance|Contracts and loss control|Placement notes)$/m,
      );
    const footer = sections.at(-1).split(/\n(?=Broker interview record)/);
    sections[sections.length - 1] = footer[0];
    return `<div class="extracted"><small>${clean(lines[0])}</small><h3>${clean(lines[1])}</h3>${paragraph(lines[2])}
      ${each(sections, (v, i) => (i % 2 ? title(v) : v.trim() ? paragraph(v.replaceAll("\n", " ")) : ""))}
      ${footer[1] ? "<small>" + clean(footer[1]) + "</small>" : ""}</div>`;
  }
  if (!placement && !experience && !exhibit) return `<pre>${esc(text)}</pre>`;
  if (exhibit) {
    return `<div class="extracted"><small>${clean(lines[0])}</small><h3>${clean(lines[1])}</h3>${paragraph(lines[2])}${each(lines.slice(3), exhibitLine)}</div>`;
  }
  if (experience) {
    return (
      '<div class="extracted"><h3>' +
      clean(lines[0]) +
      "</h3>" +
      each(lines.slice(1), (line) => {
        const pair = line.match(/^(Property|General liability)\s+\/\s+(.+)$/);
        if (pair) return title(pair[1]) + paragraph(pair[2]);
        return paragraph(line);
      }) +
      "</div>"
    );
  }
  const header = `<div class="extracted"><small>${clean(lines[0])}</small><h3>${clean(lines[1])}</h3>${paragraph(lines[2])}<div class="pdfTerm">${clean(lines[3])}</div>`;
  const sections = [];
  for (const raw of lines.slice(5)) {
    if (
      /^(Business activity|Installation and subcontractors|General liability\s+\/|Property\s+\/|\d+\s)/.test(
        raw,
      )
    ) {
      sections.push({ heading: raw, content: [] });
    } else {
      if (!sections.length) sections.push({ heading: "", content: [] });
      sections.at(-1).content.push(raw);
    }
  }
  return (
    header +
    each(sections, ({ heading, content }) => {
      const body = content.join(" ");
      const limits = body.match(
        /^(\$\S+) each occurrence \/ (\$\S+) general \/ (\$\S+) products and completed work$/,
      );
      const values = limits
        ? row("Each occurrence", limits[1]) +
          row("General", limits[2]) +
          row("Products and completed work", limits[3])
        : /^\d+\s/.test(heading)
          ? each(content, (raw) => {
              const parts = raw.match(
                /^(Building|Contents including stock|Construction and protection) (.+)$/,
              );
              return parts ? row(parts[1], parts[2]) : paragraph(raw);
            })
          : paragraph(body);
      return (heading ? title(heading) : "") + values;
    }) +
    `<small class="pdfFoot">${clean(lines[4])}</small></div>`
  );
}
function sourceBody(d) {
  if (d.problem)
    return '<p class="warning">This file is damaged. Request a readable copy before using it.</p>';
  if (d.evidence.cells) return scheduleView(d);
  const manual = d.evidence.manual_pages || [];
  const pages = [
    ...new Set([...keys(d.evidence.pages || {}), ...manual.map(String)]),
  ].sort((a, b) => Number(a) - Number(b));
  return each(pages, (n) => {
    const text = d.evidence.pages?.[n] || "";

    return `<section class="pdfPage" data-ref="${d.key}-p${esc(n)}"><div class="pageLabel">Page ${esc(n)} of ${pages.length}<span>${d.evidence.sheet ? "Spreadsheet cells" : text ? "Text from PDF" : "Scan"}</span></div>
      ${readPage(text)}
      ${manual.map(String).includes(n) ? '<p class="warning">Visual check needed. Open the original page.</p>' : ""}</section>`;
  });
}
function evidenceRail(r) {
  const files = docs().reverse();
  const revisions = [...new Set(files.map((f) => f.rev))];
  return `<div class="dockGroup"><h3>Documents <small>${files.length}</small></h3>${each(
    revisions,
    (rev) =>
      (r.rev > 1
        ? `<div class="revisionLabel">Revision ${rev} · ${date(r.messages.find((m) => m.revision === rev).received, true)} ET</div>`
        : "") +
      each(files.filter((f) => f.rev === rev).reverse(), (d) => {
        const sheet = d.evidence?.cells && r.checks.schedules[d.key],
          count = keys(d.evidence?.pages || {}).length;
        const meta = d.problem
          ? "PDF · Unable to open"
          : d.evidence?.manual_pages?.length
            ? "Scan · Check original"
            : sheet
              ? `${sheet.sites} ${sheet.sites === 1 ? "site" : "sites"} · ${sheet.buildings} ${sheet.buildings === 1 ? "building" : "buildings"}`
              : d.evidence?.sheet
                ? "XLSX · " + esc(d.evidence.sheet)
                : `PDF · ${count} ${count === 1 ? "page" : "pages"}`;
        return `<button class="attachment" data-do="source:${d.key}"><i class="${d.evidence?.sheet ? "greenFile" : "redFile"}">${icon(d.evidence?.sheet ? "Sheet" : "FileText")}</i><span>${esc(d.filename)}<small>${meta}</small></span>${icon("ChevronRight")}</button>`;
      }),
  )}</div>
    <div class="dockGroup"><h3>${r.rev === 1 ? "Broker request" : "Latest broker email"}</h3><button class="mailPreview" data-do="source:r${r.rev}-email"><strong>${icon("Mail")}${esc(r.contact)}</strong><small>${date(r.messages.at(-1).received, true)} ET</small><p>${esc(r.messages.at(-1).body.split(/\r?\n\r?\n/)[0])}</p></button></div>
    <div class="dockGroup"><h3>File details</h3><dl>${each(
      [
        ["Reply requested", displayDue(r.due)],
        ["Assistant", who("sarah")],
        [
          "Underwriter",
          [
            ...new Set(
              (keys(r.state.requests).length
                ? keys(r.state.requests)
                : ["package"]
              ).map((k) => who(r.state.owners[k])),
            ),
          ].join(" / "),
        ],
        r.sourceReview
          ? ["Review", r.action]
          : ["Broker reply", r.answered ? "Recorded" : "Outstanding"],
      ],
      ([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`,
    )}</dl>
    <div class="resourceLinks">${r.state.review ? btn("reviewRecord", "Review details", "railResource", "FileText") : ""}${btn("panelAnalysis", "File analysis", "railResource", "ClipboardList")}<a class="railResource" target="_blank" rel="noopener" href="${guideUrl()}">${icon("BookOpen")}Appetite guide <small>${esc(r.checks.guide)}</small></a></div></div>`;
}
