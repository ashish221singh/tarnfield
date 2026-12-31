function reviewForm() {
  const r = record,
    t = r.checks,
    v = r.state,
    f = v.review?.details.facts || {};
  // Preserve the source wording from the supported application layouts.
  const application = docs().find((d) => d.key + "-p1" === t.application);
  const page = application?.evidence?.pages?.[1] || "";
  const term =
    page.match(/^Requested term[ \t]+(.+)$/im)?.[1] ||
    page.match(/^[a-z]+ \d{1,2}, \d{4} through [a-z]+ \d{1,2}, \d{4}$/im)?.[0];
  const scopes = { package: "Combined package", independent: "Separate lines" },
    requests = {
      interest: "Indication of interest",
      terms: "Quote / terms",
      review: "Review only",
    };
  const industries = {
    office_furniture_distribution: "Office furniture distribution",
    restaurant_equipment_distribution: "Restaurant equipment distribution",
    manufacturing: "Manufacturing",
    other_confirmed: "Other verified business",
    unknown: "Needs clarification",
  };
  const installer = {
    unknown: "Unconfirmed",
    none: "No installation",
    customer: "Customer hires directly",
    subcontract: "Applicant hires a subcontractor",
    applicant: "Applicant installs",
  };
  const uses = {
    warehouse: "Warehouse",
    distribution_center: "Distribution center",
    depot: "Depot",
    finished_storage: "Finished storage",
    upholstery_manufacturing: "Upholstery manufacturing",
    workshop: "Workshop",
    other_confirmed: "Other confirmed use",
    unknown: "Unconfirmed",
  };
  const initial = r.hints.industry,
    install = f.installer || r.hints.installer;
  const sch = Object.fromEntries(
    entries(t.schedules).map(([id, s]) => [
      id,
      `Revision ${id.slice(1).split("-")[0]} · ${s.sites} ${s.sites === 1 ? "site" : "sites"} · ${currency(s.subtotal_usd)}`,
    ]),
  );
  const reports = Object.fromEntries(
    entries(t.reports).map(([id, s]) => [
      id,
      "Issued " + dateOnly(s.issued) + " · " + label(s.status),
    ]),
  );
  const ask = f.requests?.package || r.hints.package;
  const independent = f.scope ? f.scope === "independent" : !!splitText();
  const requestFields = (sep) =>
    sep
      ? select(
          "property",
          "Property request",
          requests,
          f.requests?.property || r.hints.property,
        ) +
        select(
          "gl",
          "Liability request",
          requests,
          f.requests?.gl || r.hints.gl,
        )
      : select("package", "Broker request", requests, ask);
  const activeSheet = f.schedule || scheduleKey(),
    activeReport = f.report || reportKey();
  const assigned =
    vals(v.referrals).find((x) => !v.decisions[x.details.line])?.details
      .recipient || "morgan";
  const recipient = first(assigned);
  const count = (n, noun) => n + " " + noun + (n === 1 ? "" : "s");
  const choice = (key, title, choices, current) =>
    keys(choices).length > 1
      ? select(key, title, choices, current)
      : `<input type="hidden" name="${key}" value="${esc(current)}">`;
  const title = (text, refs = "") =>
    `<div class="checkTitle"><h3 tabindex="-1">${text}</h3><div class="sourceGroup">${refs}</div></div>`;
  const confirm = (key, text, checked = false) =>
    `<label class="check attestation"><input type="checkbox" name="${key}" ${checked ? "checked" : ""} ${key === "identity" ? "required" : ""}><span>${esc(text)}</span>${key === "identity" ? "<small aria-hidden='true'>Required</small>" : ""}</label>`;
  const buildingDrafts = new Map();
  function buildingFields(key) {
    const s = t.schedules[key];
    const incomplete = s.city_differences.length || s.missing_values.length;
    const rows = each(s.rows, (row, i) => {
      const name = row.address + " · Building " + row.building;
      const use =
        buildingDrafts.get(key)?.[i] ||
        (key === f.schedule && f.uses?.[row.source]) ||
        {
          Warehouse: "warehouse",
          Workshop: "workshop",
          "Distribution center": "distribution_center",
          Depot: "depot",
        }[row.label] ||
        (/^Owned warehouse sites\s+\d+\b/im.test(page) && !s.city_differences.length && initial !== "manufacturing"
          ? "warehouse" : "unknown");
      return `<div class="buildingRow">
        <div class="siteName"><strong>${esc(row.address)}</strong><small>Building ${esc(row.building)}</small></div>
        <div class="siteAmount"><small>Building</small>${currency(row.building_usd)}</div>
        <div class="siteAmount"><small>Contents</small>${currency(row.contents_usd)}</div>
        ${select("use" + i, "Use for " + name, uses, use)}
      </div>`;
    });
    return (
      `<div class="buildingList">
      <div class="buildingLabels"><span>Location</span><span>Building</span><span>Contents</span><span>Building use</span></div>
      ${rows}
      <div class="totalLine"><span>${count(s.sites, "site")} · ${count(s.buildings, "building")}</span><span>Subtotal <strong>${currency(s.subtotal_usd)}</strong></span></div>
    </div>` +
      (incomplete
        ? '<p class="taskCaution">The schedule is incomplete. Ask the broker for ' +
          (s.city_differences.length
            ? "a corrected list of locations"
            : "the missing values") +
          ". You can share the other checks now.</p>"
        : confirm(
            "values",
            "I verified each building’s use and insured values.",
            key === f.schedule && !buildingDrafts.has(key) && f.values_verified,
          ))
    );
  }
  function claimCheck(key) {
    const report = t.reports[key];
    const claims = t.claims.filter((c) => c.source.startsWith(key + "-"));
    const period = report.periods
      .map((pair) => pair.map(dateOnly).join(" – "))
      .join(", ");
    return `<dl class="periodFacts"><div><dt>Reporting period</dt><dd>${esc(period || "Dates unavailable")}</dd></div><div><dt>Issued</dt><dd>${esc(dateOnly(report.issued))}</dd></div></dl>
    ${report.status === "period_covered" ? "" : '<p class="taskCaution">' + esc(reportNote(report, key)) + "</p>"}
    ${
      claims.length
        ? `<div class="lossList"><div class="claimRow claimLabels"><span>Claim</span><span>Status</span><span>Incurred</span></div>
      ${each(
        claims,
        (
          c,
        ) => `<div class="claimRow"><div><strong>${esc(c.claim)}</strong><small>${esc(label(c.scope))}</small></div>
      <div><span class="lossStatus ${c.status === "Open" ? "unresolved" : ""}">${esc(c.status)}</span>${c.outstanding ? "<small>" + currency(c.outstanding) + " outstanding</small>" : ""}</div>
      <strong>${currency(c.incurred)}</strong></div>`,
      )}
    </div>`
        : '<p class="checkHint">No individual claims were extracted. Check the original report for both lines.</p>'
    }
    ${each(
      claims.filter((c) => c.check !== "reconciled"),
      (c) =>
        '<p class="taskCaution">Check claim ' +
        esc(c.claim) +
        ". Paid (" +
        currency(c.paid) +
        ") and outstanding (" +
        currency(c.outstanding) +
        ") don’t match the reported incurred amount.</p>",
    )}
    ${confirm("loss", "I reviewed the claims and open losses for both lines.", key === f.report && f.gl_loss_review && f.property_loss_review)}`;
  }
  const fields = ["identity", "values", "loss", "why"];
  const steps = ["Coverage", "Property", "Claims", "Note"];
  const form = taskForm(
    actor === "sarah" ? "Prepare the handoff" : "Verify the evidence",
    `<p class="taskLead"><strong>${esc(r.name)}</strong> · Revision ${r.rev}</p>
    <p>Check the suggested details against the sources. Leave anything you can’t verify open for follow-up.</p>
    <div class="reviewLinks" role="group" aria-label="Jump to review section">${each(steps, (name, i) => `<button type="button" data-jump="${i}"><span>${i + 1}</span> ${name}<small class="visuallyHidden"></small></button>`)}</div>
    <section class="taskSection">${title("Applicant and coverage", cite(t.application) + cite("r1-email") + (r.rev > 1 ? cite("r" + r.rev + "-email") : ""))}
      <dl class="periodFacts applicationFacts"><div><dt>Requested term</dt><dd>${esc(term || "Check the application")}</dd></div><div><dt>Liability per occurrence</dt><dd>${currency(t.limits_usd.occurrence)}</dd></div></dl>
      <div class="taskGrid">${select("scope", "Coverage handling", scopes, independent ? "independent" : "package")}<div id="requestFields">${requestFields(independent)}</div>
      ${select("industry", "Business activity", industries, f.industry || initial)}${select("installer", "Who arranges installation?", installer, install)}</div>
      <p class="taskCaution" id="scopeWarning" role="status" hidden>There’s no clear broker permission for separate reviews. Choose Combined package or ask the broker to confirm.</p>
      ${confirm("identity", "I verified the applicant, coverage and policy term.")}
    </section>
    <section class="taskSection">${title("Buildings and values", '<span id="chosenSheet">' + cite(activeSheet) + "</span>")}
      ${choice("schedule", "Property schedule", sch, activeSheet)}
      <div id="buildingFields">${buildingFields(activeSheet)}</div></section>
    <section class="taskSection">${title("Claims history", '<span id="chosenReport">' + (activeReport ? cite(activeReport) : "") + "</span>")}
      ${activeReport ? choice("report", "Claims report", reports, activeReport) + `<div id="claimCheck">${claimCheck(activeReport)}</div>` : '<p class="taskCaution">There’s no readable claims report. Ask for a replacement before quoting. You can still share the rest of this review.</p>'}</section>
    <section class="taskSection reviewNote">${title(actor === "sarah" ? "Handoff to " + esc(recipient) : "Review record")}
    ${note(actor === "sarah" ? "Note for underwriting (required)" : "Review note (required)", "What did you confirm? What still needs attention?")}
    <p class="handoffState" role="status"></p></section>`,
    actor === "sarah" ? "Send to underwriting" : "Save evidence review",
    (b) => {
      b.requests =
        b.scope === "independent"
          ? { property: b.property, gl: b.gl }
          : { package: b.package };
      b.uses = t.schedules[b.schedule].rows.map((row, i) => b["use" + i]);
      for (const k of ["values", "loss", "identity"]) b[k] = !!b[k];
      return act(
        "review",
        b,
        actor === "sarah"
          ? "Review shared with " + recipient + "."
          : "Evidence review saved.",
      );
    },
  );
  if (!form) return;
  form.classList.add("reviewSheet");
  const controls = form.elements;
  const sections = [...form.querySelectorAll(".taskSection")];
  const links = [...form.querySelectorAll("[data-jump]")];
  links.forEach(
    (link, i) =>
      (link.onclick = () => {
        const target = sections[i].querySelector("h3");
        target.focus({ preventScroll: true });
        sections[i].scrollIntoView({
          block: "start",
          behavior: still.matches ? "instant" : "smooth",
        });
      }),
  );
  if (controls.report)
    controls.report.onchange = () => {
      $("#chosenReport").innerHTML = cite(controls.report.value);
      $("#claimCheck").innerHTML = claimCheck(controls.report.value);
    };
  const requestDraft = {};
  controls.scope.onchange = (e) => {
    for (const el of form.querySelectorAll("#requestFields select"))
      requestDraft[el.name] = el.value;
    $("#requestFields").innerHTML = requestFields(
      e.target.value === "independent",
    );
    for (const el of form.querySelectorAll("#requestFields select"))
      if (requestDraft[el.name]) {
        el.value = requestDraft[el.name];
        el.parentElement.firstElementChild.textContent =
          el.selectedOptions[0].text;
      }
  };
  let displayedSheet = activeSheet;
  controls.schedule.onchange = (e) => {
    buildingDrafts.set(
      displayedSheet,
      [...form.querySelectorAll(".buildingRow select")].map((el) => el.value),
    );
    displayedSheet = e.target.value;
    $("#chosenSheet").innerHTML = cite(e.target.value);
    $("#buildingFields").innerHTML = buildingFields(e.target.value);
  };
  function reviewStatus() {
    const needsPermission = controls.scope.value === "independent" && !r.splitInstruction;
    const warning = form.querySelector("#scopeWarning");
    warning.hidden = !needsPermission;
    controls.scope.setAttribute("aria-invalid", String(needsPermission));
    if (needsPermission) controls.scope.setAttribute("aria-describedby", warning.id);
    else controls.scope.removeAttribute("aria-describedby");
    controls.identity.disabled = needsPermission;
    const missingUse = !!form.querySelector('.buildingRow option[value="unknown"]:checked');
    if (controls.values) {
      if (missingUse) controls.values.checked = false;
      controls.values.disabled = missingUse;
      controls.values.nextElementSibling.textContent = missingUse ?
        "Confirm each building’s use above, or leave values open for follow-up." :
        "I verified each building’s use and insured values.";
    }
    const open = [
      !controls.values?.checked && "property values",
      !controls.loss?.checked && "claims history",
      controls.installer.value === "unknown" && "installation",
      controls.industry.value === "unknown" && "business activity",
      !!form.querySelector('.buildingRow option[value="unknown"]:checked') &&
        "building use",
      keys(v.questions).length && "broker questions",
    ].filter(Boolean);
    const ready = controls.identity.checked && controls.why.value.trim();
    const action =
      actor === "sarah"
        ? open.length
          ? "Share partial review"
          : "Send to " + recipient
        : "Save evidence review";
    const submit = form.querySelector("[type=submit]");
    submit.textContent = action;
    submit.disabled = needsPermission;
    form.querySelector(".handoffState").textContent =
      needsPermission ? "Review coverage handling in step 1 before continuing." : (!ready
        ? !controls.identity.checked
          ? "Confirm the applicant and coverage. "
          : "Add a note to continue. "
        : "") +
      (open.length
        ? "Still open — " + open.join(", ") + "."
        : actor === "sarah"
          ? recipient + " will review the evidence and decide how to proceed."
          : "Save to see the decisions available to you.");
    links.forEach((link, i) => {
      const field = controls[fields[i]];
      const done = !!(i === 3 ? field.value.trim() : field?.checked);
      link.dataset.done = String(done);
      link.lastElementChild.textContent = done
        ? ", checked"
        : field
          ? ", open"
          : ", needs evidence";
      link.firstElementChild.innerHTML = done ? icon("Check") : String(i + 1);
    });
  }
  form.addEventListener("change", (e) => {
    if (e.target.matches(".buildingRow select") && controls.values)
      controls.values.checked = false;
    if (e.target.closest(".taskGrid")) controls.identity.checked = false;
    reviewStatus();
  });
  controls.why.addEventListener("input", reviewStatus);
  reviewStatus();
  contextualGuide();
}
