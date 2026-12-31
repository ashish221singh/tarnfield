// Demo controls live outside the case. A guide step never submits a human decision.
function queueGuide() {
  const row = $(".queue .open");
  if (query.value.trim())
    return row
      ? {
          title: "Check the match",
          text: "Search includes everyone’s submissions. Open a result to review its sources and mail.",
        }
      : {
          title: "Try another search",
          text: "Clear the search to return to your queue.",
        };
  if (scope === "Shared submissions")
    return {
      title: tab === 2 ? "Review the outcome" : "Follow a submission",
      text: !row
        ? "Choose All to see the full register."
        : tab === 2 || actor === "alex"
          ? "Open a file and choose History in Case details to trace its decisions."
          : "See who owns each action. Open a file to read the broker’s request and the team’s work.",
    };
  if (actor === "alex") {
    if (!row) return {
      title: tab ? "No completed inspections" : "You’re caught up",
      text: tab ? "Open To inspect to check outstanding decisions." : "You’ll find inspected records under Completed.",
    };
    const item = data.items.find(r => r.id === row.dataset.file);
    return {
      title: item.action,
      text: tab ? "You can reopen this record to read the evidence. New decisions will appear under To inspect."
        : "Open the submission and inspect each outstanding decision. Saved records stay available in Completed.",
    };
  }
  if (!row)
    return {
      title: tab ? "Nothing on hold" : "No tasks right now",
      text: tab
        ? "Check Needs action for work you can do now."
        : $(".queue [data-tab='1'] .count")?.textContent !== "0"
          ? "Open Waiting to follow up on a request."
          : "Open Shared submissions to follow a file, or choose a scenario to try another role.",
    };
  const file = data.items.find((item) => item.id === row.dataset.file);
  if (file.sourceReview)
    return {
      title: file.complete ? "Review complete" : "Review uploaded evidence",
      text: file.complete
        ? "Open History for both review notes."
        : file.owner === "sarah"
          ? "Check the submitted evidence and pass your notes to Morgan."
          : "Open the handoff as Morgan to record your review.",
    };
  const task = file.todo[actor];
  const advice = {
    sarah:
      task === "Check missing location"
        ? "Match each location on the application to a site on the schedule."
        : task === "Verify broker reply"
          ? "Compare the broker’s reply with the questions you sent."
          : "Check the broker’s request against the documents. Ask about any gaps before handing it over.",
    morgan:
      task === "Review liability limits"
        ? "Check the requested limits against the application before deciding whether to refer."
        : task === "Reply to broker"
          ? "Review the decision and prepare the broker’s reply."
          : "Check the evidence and your authority before deciding whether to refer.",
    riley:
      task === "Accept referral"
        ? "Read the referral reason before accepting the file."
        : "Review the handoff and check what you can approve.",
    jamie:
      "Review the referral reason and the authority limit before accepting.",
    alex: "Use History to trace the decision back to its evidence.",
  };
  return {
    title: (tab ? "Check " : "Open ") + file.name.split(" ")[0],
    text: tab
      ? "Check the latest update in the file. The guide will flag any reply you can simulate."
      : advice[actor],
  };
}
function guideStep(r) {
  if (!r) return queueGuide();
  if (r.sourceReview)
    return r.complete
      ? {
          title: "Review complete",
          text: "Both notes are in History. Return to My work to start another file.",
        }
      : {
          title:
            r.owner === "sarah"
              ? "Check the original files"
              : "Review the handoff",
          text:
            r.owner === "sarah"
              ? "Compare the email and source passages. Share your notes with Morgan."
              : "Check Sarah’s notes against the files and record your findings. This ends the source review.",
          ...(r.owner !== actor ? { role: r.owner } : {}),
        };
  const v = r.state,
    pending = r.workflow.pending;
  const task = $(".taskForm h2")?.textContent;
  if (task) {
    const isDraft = ["Email draft", "Preview reply"].includes(task);
    let text;
    if (isDraft)
      text =
        "Only the simulated mailbox receives this reply. Check the recipient and wording before you send.";
    else if (task.includes("handoff") || task === "Verify the evidence")
      text =
        "Use the section links to check coverage, property and claims. A partial review can go to underwriting with open checks.";
    else if (task.startsWith("Verify"))
      text =
        "Compare the evidence with the request. Record what changed and why it resolves the issue.";
    else if (task.startsWith("Refer") || task === "Accept referral")
      text =
        "Review the referral reason and authority. You’ll be able to change roles here after saving.";
    else
      text =
        "Review the evidence and record your reason. Any policy entry stays in the simulated policy system.";
    return {
      title: isDraft ? "Review before sending" : task,
      text,
      task: true,
    };
  }
  const answered = r.workflow.received.length > 0;
  const canReceive =
    actor === "sarah" && keys(r.replies).length && pending.length && !answered;
  const move = (id, reason) => ({
    title: {
      sarah: "Check the new evidence",
      morgan: "Underwriter handoff",
      riley: "Senior review",
      jamie: "Chief review",
      alex: "Audit the decision",
    }[id],
    text: reason,
    role: id,
  });
  const notify = r.workflow.noticeDue.length > 0;
  const hasRecord = keys(v.decisions).length;
  const ref = vals(v.referrals).find((x) => !v.decisions[x.details.line]);
  if (actor === "alex" && !r.inspectionStatus.total)
    return move(
      "sarah",
      "Start by checking the broker’s submission. The audit trail will grow as people record their work.",
    );
  if (actor === "alex" && r.inspectionStatus.done)
    return {
      title: "Inspection complete",
      text: "All recorded decisions have been inspected. Return to submissions to choose another case.",
    };
  if (actor === "alex")
    return {
      title: r.action,
      text: `${r.inspectionStatus.finished} of ${r.inspectionStatus.total} inspected. Check the evidence and rationale for each decision separately.`,
    };
  if (
    r.complete ||
    (hasRecord && !notify && !r.todo[actor] && !ref && !pending.length)
  )
    return move(
      "alex",
      r.workflow.termsDue.length
        ? "The broker has the notice. Terms still need to be issued in the policy system. You can inspect the record now."
        : "The broker response is recorded. Inspect the audit trail as Compliance.",
    );
  if (canReceive && v.review && !ref && r.hints.elevated)
    return move(
      "morgan",
      "The partial review is ready. Morgan can consider referral while the broker gathers the missing evidence.",
    );
  if (canReceive && r.hints.elevated && !v.review && !ref)
    return {
      title: "Try a broker reply",
      text: "Bring in the broker’s replacement or choose Share available facts to explore early referral.",
      reply: true,
    };
  if (canReceive) {
    return {
      title: "Bring in a reply",
      text:
        "Your message is in the sample inbox. Bring in " +
        firstName() +
        "’s reply, then verify the new evidence.",
      reply: true,
    };
  }
  if (answered && actor === "sarah")
    return {
      title: "Check the update",
      text: "Compare each answer with the new evidence. Verify it before updating the review.",
    };
  if (answered && actor !== "sarah" && !hasRecord)
    return move(
      "sarah",
      "New evidence arrived. Verify each broker answer before updating the review.",
    );
  if (notify && actor !== "morgan")
    return move(
      "morgan",
      "The decision is recorded. Morgan owns the reply to the broker.",
    );
  if (actor === "morgan" && notify)
    return {
      title: "Reply to the broker",
      text: "Preview the decision email. It stays in the simulated mailbox.",
      target: ".primary[data-do^='respond:']",
    };
  if (
    actor === "morgan" &&
    r.workflow.needsSplit
  )
    return {
      title: "Check separate handling",
      text: "Compare the broker’s request with the permission to review each coverage separately.",
    };
  if (actor === "morgan" && ref && keys(r.options).length && v.split)
    return {
      title: "Review the remaining coverage",
      text: "Your referral is recorded. Decide the other line separately and send its notice before switching roles.",
      target: ".primary[data-do^='decision:']",
    };
  if (ref && !ref.accepted) {
    const id = ref.details.recipient;
    if (actor !== id)
      return move(
        id,
        "Switch to the receiving underwriter to review and accept the referral.",
      );
    return {
      title: "Accept the referral",
      text: "Read the referral reason, then accept responsibility before assessing the evidence.",
    };
  }
  if (actor === "sarah") {
    if (v.review)
      return move(
        ref?.details.recipient || "morgan",
        "Sarah’s review is saved. Continue as the underwriter to check the evidence and authority.",
      );
    if (pending.length)
      return {
        title: "Waiting for evidence",
        text: "There’s no further simulated reply for this file. Share the available facts, or continue with another case.",
      };
    if (r.topics.length && r.rev === 1)
      return {
        title: "Review the draft",
        text: "Check the sources, then review the broker questions. Mail stays in the demo.",
      };
    return {
      title: "Prepare the handoff",
      text: "Verify the available evidence and add your reasoning. Sarah can share facts. The underwriter makes the decision.",
    };
  }
  if (!v.review && actor === "morgan" && r.hints.elevated && !pending.length)
    return {
      title: "Check liability limits",
      text: "Review the application and limits. A referral can proceed while a readable report is outstanding.",
    };
  if (!v.review)
    return move(
      "sarah",
      "Sarah can check the current evidence and prepare a handoff for underwriting.",
    );

  if (ref && actor !== ref.details.recipient)
    return move(
      ref.details.recipient,
      "Review the referred file in the receiving underwriter’s role.",
    );
  if ($(".startBrief .primary[data-do=review]"))
    return {
      title: "Finish the open checks",
      text: "Check the source documents before confirming values or claims. Leave uncertain facts open.",
    };
  if (actor === "jamie" && ref?.accepted)
    return {
      title: "Chief review reached",
      text: "This scenario ends at acceptance. Inspect the referral and the authority limit in History.",
    };
  if (pending.length && keys(r.replies).length && ref?.accepted)
    return move(
      "sarah",
      "The broker can now send the replacement. Return to Sarah to receive it.",
    );
  const next = $(".startBrief .primary[data-do^='decision:']")
    ?.dataset.do.split(":")
    .at(-1);
  if (next === "riley" || next === "jamie")
    return {
      title: "Check referral authority",
      text: "Review the limit and any exceptions. Choose the appropriate reviewer and record your reason. A referral stays internal.",
    };
  return {
    title: "Make a decision",
    text: "Check the evidence and your authority. Record your own choice and reason. Morgan handles the broker response.",
  };
}
function updateGuide() {
  const box = $("#walkthrough"),
    toggle = $("#guideToggle");
  if (!record && !data.items.length) {
    box.hidden = toggle.hidden = true;
    box.replaceChildren();
    return;
  }
  const step = guideStep(record);
  const prompt = !!(step.role || step.reply);
  const suggested = prompt && box.dataset.mode !== "min";
  const show =
    box.dataset.mode === "open" ||
    (box.dataset.mode !== "min" && hasGuideRail());
  toggle.hidden = show && hasGuideRail();
  const cue = suggested && !show;
  toggle.classList.toggle("suggested", cue);
  toggle.title = cue
    ? "Next step · " + step.title
    : show
      ? "Hide demo guide"
      : "Show demo guide";
  const phase =
    !record || record.sourceReview
      ? 0
      : actor === "alex" || step.role === "alex"
        ? 4
        : step.reply ||
            step.role === "sarah" ||
            (actor === "sarah" && !record.state.review)
          ? 1
          : step.title === "Reply to the broker" ||
              $(".taskForm h2")?.textContent === "Preview reply"
            ? 3
            : 2;
  toggle.innerHTML =
    "<i></i>Guide" +
    (box.dataset.mode === "min" ? "" : "<span>" + esc(step.title) + "</span>");
  toggle.setAttribute("aria-expanded", String(show));

  box.hidden = !show;
  if (!show) {
    box.replaceChildren();
    return;
  }
  const target = guideTarget(step);
  const label = target?.matches("button")
    ? target.textContent.trim()
    : {
        identity: "Confirm the applicant and coverage",
        manual: "Confirm your evidence review",
        why: "Add your note",
        excerpt: "Check the broker’s instruction",
      }[target?.name] || target?.closest("label")?.innerText.trim();
  const action = step.reply
    ? btn("reply", "Simulate reply", "guideAction", "Mail")
    : step.role
      ? btn("as:" + step.role, "Continue as " + first(step.role), "guideAction")
      : target
        ? btn("locate", "Show me where", "guideLink")
        : "";
  const footer = step.task
    ? ""
    : `<footer>${btn("people", "Roles", "guideLink")}${btn("demo", data.library.length ? "Samples" : "Scenarios", "guideLink")}</footer>`;
  const stages = ["Intake", "Underwriting", "Response", "Audit"];
  const hint =
    record && label && !step.role && !step.reply
      ? `<div class="guideNext"><small>${target.matches("button") ? "Next action" : "Next field"}</small><strong>${esc(label)}</strong></div>`
      : "";
  box.innerHTML = `<div class="guideBar"><span><i></i>Simulation</span>${chatIcon("minGuide", "Dismiss guide", "X")}</div>
    ${phase ? `<div class="guideTrack" aria-hidden="true">${each(stages, (s, i) => `<i class="${i < phase ? "passed" : ""}" title="${s}"></i>`)}</div><div class="guidePhase">${stages[phase - 1]} · ${first(actor)}</div>` : ""}
    <div aria-live="polite"><h2>${esc(step.title)}</h2><p>${esc(step.text)}</p></div>${hint}${action}
    ${footer}`;
}
const wideGuide = matchMedia("(min-width: 901px) and (min-height: 640px)");
function hasGuideRail() {
  return wideGuide.matches && !shell.classList.contains("hide");
}
// Only the navigation list shortens. The guide never inserts space into the file.
new ResizeObserver(([entry]) => {
  document
    .querySelector("#sidebar")
    .style.setProperty("--guide-height", entry.target.offsetHeight + "px");
}).observe(document.querySelector("#walkthrough"));
wideGuide.addEventListener("change", () => {
  if (typeof data !== "undefined" && data) contextualGuide();
});
function guideTarget(step = guideStep(record)) {
  if (!record) {
    if ($(".queue .open")) return $(".queue .open");
    if (
      title() === "My work" &&
      (tab || $(".queue [data-tab='1'] .count")?.textContent !== "0")
    )
      return $(".queue [data-tab='" + (1 - tab) + "']");
    return $(".queue .empty button") || $(".queue [data-do=clear]");
  }
  return (
    $(".reviewSheet [name=identity]:not(:checked)") ||
    $(".taskForm :invalid") ||
    $(".taskForm [type=submit]:enabled") ||
    $(".taskForm .draftTopics input") ||
    (step.target && $(".startBrief " + step.target)) ||
    $(".startBrief .quickWork .primary") ||
    $(".startBrief .quickWork button")
  );
}
function locateStep() {
  const el = guideTarget();
  if (!el) return;
  if (!hasGuideRail()) guideMode("min");
  el.scrollIntoView({
    block: "center",
    behavior: still.matches ? "instant" : "smooth",
  });
  el.focus({ preventScroll: true });
  el.classList.add("spotlight");
  setTimeout(() => el.classList.remove("spotlight"), 2300);
}
function guideMode(mode) {
  const box = $("#walkthrough");
  if (mode === "open" && deskChat?.open && compactDesk.matches) closeDock();
  box.dataset.mode = mode;
  updateGuide();
  (box.hidden ? $("#guideToggle") : box.querySelector("button")).focus({
    preventScroll: true,
  });
}
function contextualGuide() {
  const box = $("#walkthrough");
  if (!hasGuideRail() && box.dataset.mode === "open") box.dataset.mode = "";
  const context = JSON.stringify([
    record?.id || scope,
    actor,
    record?.state.snapshot,
    $(".taskForm h2")?.textContent,
  ]);
  if (box.dataset.context !== context && box.dataset.mode === "min")
    box.dataset.mode = "";
  box.dataset.context = context;
  updateGuide();
}
document.addEventListener("pointerdown", (e) => {
  const box = $("#walkthrough");
  if (
    !hasGuideRail() &&
    !box.hidden &&
    !e.target.closest("#walkthrough, #guideToggle, dialog")
  ) {
    box.dataset.mode = "";
    updateGuide();
  }
});
document.addEventListener("change", (e) => {
  // Textareas already update on input. Redrawing on blur removes the button under the pointer.
  if (
    e.target.matches(".taskForm select, .taskForm input") &&
    !$("#walkthrough").hidden
  )
    updateGuide();
});
document.addEventListener("input", (e) => {
  if (e.target.matches(".taskForm textarea") && !$("#walkthrough").hidden)
    updateGuide();
});
document.addEventListener(
  "keydown",
  (e) => {
    if (
      e.key === "Escape" &&
      !$("dialog[open]") &&
      !$("#rolePicker").matches(":popover-open") &&
      !$("#walkthrough").hidden &&
      ($("#walkthrough").contains(e.target) || !hasGuideRail())
    ) {
      e.stopImmediatePropagation();
      guideMode("min");
    }
  },
  true,
);
