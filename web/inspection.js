// Use the exact sent message, topic and operation from the decision snapshot.
function auditQuestions(x) {
  const rows = [];
  for (const sent of x.deliveries.filter(e => e.channel === "broker" && e.payload.kind === "clarify")) {
    const topics = sent.payload.topics;
    const blocks = sent.payload.text.trim().split(/\r?\n\r?\n/);
    for (const [i,topic] of topics.entries()) {
      const check = x.history.find(e => e.kind === "answer_verified" &&
        e.details.operation === sent.operation_id && e.details.topic === topic);
      const source = check?.details.source;
      const msg = source && x.messages.find(m => m.revision === revisionOf(source));
      const question = blocks.length === topics.length + 2 ? blocks[i+1] : sent.payload.text;
      const reply = msg && brokerText(msg);
      rows.push(`<div class="auditExchange">
        <h4>${esc(label(topic))}</h4>
        <div><small>${esc(who(sent.actor))} asked</small><p>${esc(question)}</p></div>
        ${check ? `<div class="brokerWords"><small>${esc(record.contact)} replied · Revision ${msg?.revision || check.revision}</small>
          ${reply ? `<p>${esc(reply)}</p>` : ""}<div class="sourceGroup">${cite(source)}</div></div>
          <div><small>${esc(who(check.actor))} marked this resolved · ${esc(date(check.created,true))} ET</small>
          <p>${esc(check.details.reason)}</p></div>` : "<p>No answer was verified before this decision.</p>"}
      </div>`);
    }
  }
  return rows.length ? `<details class="auditChanges" ${rows.length === 1 ? "open" : ""}><summary>Broker questions (${rows.length})${icon("ChevronDown")}</summary>${rows.join("")}</details>` : "";
}
function decisionEvidence(x) {
  const d=x.decision.details, ev=d.evidence, report=x.recommendation?.details;
  const earlier=x.history.find(h=>h.sequence===ev.prior_referral);
  const previous=x.history.filter(h=>h.kind==="agent_report" && h.revision<ev.revision).at(-1);
  const verified=x.policy.details.verified_usd;
  const scope=d.line==="package" ? "Property and general liability" : label(d.line);
  const action = d.action==="quote" ? "Quote preparation approved" :
    d.action==="refer" ? "Referred to " + who(d.recipient) : "Declined";
  const advice=report?.handoff;
  const evidence=advice ? `<small>${report.replay ? "Recorded example" : "Tarnfield Agent"} · Revision ${ev.revision}</small>
    ${each(advice.findings,f=>`<div class="auditFinding"><strong>${esc(suggestionTitle[f.suggestion] || label(f.suggestion))}</strong>
    <p>${esc(f.next_step)}</p><p>${esc(f.reason)}</p>${findingEvidence(f)}</div>`)}` :
    `<p>${esc(ev.manual_reason || "The reviewer used the original evidence.")}</p>
     ${report ? `<p>${esc(reviewSummary(report))}</p>${checkedFindings(report)}` : previous ? `<p>The latest agent report covered revision ${previous.revision}. The decision used revision ${ev.revision}.</p>` : ""}`;
  return `<section class="auditDecision">
    <small>${esc(record.name)} · Revision ${ev.revision}</small>
    <h3>${esc(action)}</h3><p>${esc(scope)}</p>
    <small>${esc(who(x.decision.actor))} · ${esc(role[x.decision.actor] || label(d.role))} · ${esc(dayOfTurn(x.decision.created))} · ${turnTime(x.decision.created)}</small>
    <h4>Decision rationale</h4><p>${esc(d.reason)}</p>
    ${earlier ? `<h4>Prior referral</h4><small>${esc(who(earlier.actor))} to ${esc(who(earlier.details.recipient))} · Revision ${earlier.revision}</small><p>${esc(earlier.details.reason)}</p>` : ""}
    <dl class="auditFacts">
    <div><dt>Verified value</dt><dd>${verified == null ? "Unconfirmed" : currency(verified)}</dd></div>
    <div><dt>Authority level</dt><dd>${esc(label(ev.assessment.authority))}</dd></div>
    <div><dt>Guide</dt><dd>${esc(x.guide.version)}</dd></div></dl></section>
    ${auditQuestions(x)}
    <section><h3>Evidence review</h3><small>${esc(who(x.review.actor))} · ${esc(date(x.review.created,true))} ET</small>
    <p>${esc(x.review.details.reason)}</p>
    <div class="sourceGroup">${each([...new Set(x.review.details.sources)],cite)}</div></section>
    <section><h3>${advice ? "Agent recommendation" : "Independent review"}</h3>${evidence}${reviewIssues(report)}</section>
    <p class="policyId">Policy reference · ${esc(x.policy.details.policy_id)}</p>`;
}
async function audit(sequence) {
  const target=record, reviewer=actor;
  const path="files/"+target.id+"/audit/"+sequence;
  const x=await api(path);
  if(target!==record || reviewer!==actor) return;
  modal("Decision record", `<div class="decisionRecord">${decisionEvidence(x)}</div>`);
  const footer=document.createElement("footer");
  footer.className="auditEnd";
  const done=target.inspections?.some(i=>String(i.decision)===String(sequence));
  const left=target.inspectionStatus?.pending.length || 0;
  footer.innerHTML=`<a class="source" href="/api/${path}" download="decision-${sequence}.json">${icon("FileText")}Download record</a>
    ${reviewer==="alex"&&!done ? btn("finishInspection",left>1 ? "Mark this record inspected" : "Finish inspection","primary") : btn("close","Close","soft")}`;
  dialog.querySelector("form").append(footer);
  const button=footer.querySelector('[data-do="finishInspection"]');
  if(button)button.onclick=async()=>{
    if(busy || target!==record || reviewer!==actor)return;
    busy=true;button.disabled=true;
    try{
      const saved=await api(path+"/finish",{actor:reviewer});
      if(target!==record || reviewer!==actor)return;
      setup(saved.queue);
      record=saved.file;
      if (scope === "My work" && !query.value.trim()) tab=record.inspectionStatus.done ? 1 : 0;
      dialog.close();
      render();
      const message=document.querySelector(".inspectionDone");
      message?.focus({preventScroll:true});
      message?.scrollIntoView({block:"center",behavior:still.matches?"instant":"smooth"});
      $(".announce").textContent=record.inspectionStatus.done
        ? "Inspection complete. The underwriting decision is unchanged."
        : "Record inspected. Next, " + record.action.toLowerCase() + ".";
    }catch(e){problem(e);$("#notice")?.scrollIntoView({block:"nearest"});}
    finally{busy=false;button.disabled=false;}
  };
}

function inspectionMessage(event) {
  const {action,line}=event.details;
  const name={quote:"quote decision",refer:"referral",decline:"decline decision"}[action] || "decision";
  const scope=line==="package" ? "property and general liability" : label(line).toLowerCase();
  return `You inspected ${esc(who(event.actor))}’s ${name} for ${esc(scope)} on revision ${event.revision}.`;
}

function reviewIssues(report) {
  const review=report?.independent_review;
  if(!review)return "";
  const round=review.correction;
  function reasons(rows,stage) {
    return each((rows||[]).filter(r=>r.verdict!=="supported" && r.explanation),r=>{
      const item=r.key==="question"?"Broker question":r.key==="answer"?"Answer":"Finding "+(Number(r.key.split("-")[1])+1);
      return `<div class="auditFinding"><small>${esc(stage)} · ${esc(item)}</small>
        <strong>${esc(label(r.verdict))}</strong>
        <p>${esc(r.explanation)}</p>${r.source_id?findingLink(r.source_id):""}</div>`;
    });
  }
  const initial=reasons(round?.original_reviews || review.reviews,"Initial check");
  if(!initial && !round)return "";
  const blocked = round?.recheck?.reviews?.some(r => r.verdict === "unsafe");
  const status = round?.status === "accepted" ? "Corrected and verified"
    : blocked ? "Why the action was blocked" : "Why the recommendation needs review";
  const result={
    accepted:"The reviewer accepted the revised wording.",
    withheld:blocked ? "" : "The revised wording still lacks support. Check the original sources before deciding.",
    review_unavailable:"Check the original sources before deciding.",
    credits_exhausted:"The correction process stopped before verification finished.",
    invalid_correction:round?.reason ? reviewReason(round.reason) : "The proposed change failed validation. Review the original evidence.",
  }[round?.status];
  return `<details class="reviewIssues"><summary>${status}${icon("ChevronDown")}</summary>
    ${result ? `<p>${esc(result)}</p>` : ""}
    ${reasons(round?.recheck?.reviews,"Recheck")}${initial}</details>`;
}
