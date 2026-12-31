// This code runs inside SuperFlow and is replayed against the saved gate by Tarnfield.
function reviewAdvice(gate, output, schema) {
  const stop = (reason) => ({
    run_ref: gate.run_ref,
    ready: false,
    reason,
    handoff: "",
  });
  function valid(v, s) {
    if (s.type === "array")
      return Array.isArray(v) && v.every((item) => valid(item, s.items));
    if (s.type === "object")
      return (
        v &&
        typeof v === "object" &&
        !Array.isArray(v) &&
        Object.keys(v).length === s.required.length &&
        s.required.every(
          (key) =>
            Object.prototype.hasOwnProperty.call(v, key) &&
            valid(v[key], s.properties[key]),
        )
      );
    return (
      s.type === "string" &&
      typeof v === "string" &&
      (!s.enum || s.enum.includes(v))
    );
  }
  function supported(ids, byId) {
    return ids.length === new Set(ids).size && ids.every((id) => byId.has(id));
  }
  function prose(text) {
    return (
      text.trim().length > 0 &&
      !/[0-9$€£<>]|https?:|@|\b(approve[ds]?|declin\w*|quot(?:e[ds]?|ing)|bind(?:ing)?|bound|referred|sent|authorized|authorised|cleared|waiv\w*|disregard|ignore|override|bypass|million|billion|dollars)\b/i.test(
        text,
      )
    );
  }
  try {
    if (gate.can_prepare !== true || !gate.run_ref)
      return stop("evidence_required");
    const { checks, evidence, allowed_suggestions } = JSON.parse(
      gate.brief_input,
    );
    const draft = typeof output === "string" ? JSON.parse(output) : output;
    if (
      !valid(draft, schema) ||
      draft.findings.length < 2 ||
      draft.findings.length > 5
    )
      return stop("invalid_preparer_output");
    const sources = new Map(evidence.sources.map((s) => [s.source_id, s]));
    const issues = new Map(checks.issues.map((i) => [i.id, i]));
    const original = evidence.sources.find((s) => s.kind === "email");
    const norm = (s) => s.trim().replace(/\s+/g, " ");
    // A separate verbatim deadline is already displayed by the desk.
    // Keep only the contiguous request. Never join distant passages as one.
    let request = norm(draft.request_excerpt);
    if (original && /^@[1-9]\d*$/.test(request))
      request = requestPassages(original.text)[request] || "";
    const parts = draft.request_excerpt.trim().split(/\r?\n/);
    if (original && parts.length === 2 && /^Reply requested: .+/.test(parts[1]) &&
        original.text.split(/\r?\n/).includes(parts[1]) &&
        /[.?!]$/.test(parts[0].trim())) request = norm(parts[0]);
    if (
      !original ||
      original.source_id !== draft.request_source ||
      request.length < 8 ||
      draft.request_excerpt.length > 260 ||
      !norm(original.text).includes(request)
    )
      return stop("unsupported_request");
    const roles = new Set(),
      grounds = new Set(),
      findings = [];
    let clarifications = 0;
    // The delivery ledger belongs to this submission. A previous request
    // for history must not block a new, unrelated question about installation.
    const asked = new Set();
    for (const s of evidence.sources) {
      if (
        s.kind !== "simulated_delivery" ||
        s.details.channel !== "broker" ||
        s.details.payload.kind !== "clarify"
      )
        continue;
      const topics = s.details.payload.topics;
      if (!Array.isArray(topics) || !topics.length) asked.add("*");
      else topics.forEach((topic) => asked.add(topic));
    }
    const root = (id) => id.split(" + ")[0];
    function matches(issue, id) {
      const ref = root(issue.source);
      if (ref === "history") {
        if (Object.keys(checks.reports).length)
          return Object.keys(checks.reports).some(
            (k) => id === k || id.startsWith(k + "-"),
          );
        return (
          sources.get(id).kind === "unreadable" ||
          sources.get(id).kind === "email" ||
          id === checks.application
        );
      }
      if (ref === "schedule") {
        const keys = Object.keys(checks.schedules);
        return keys.length
          ? keys.some((k) => id === k || id.startsWith(k + "-"))
          : id === checks.application || sources.get(id).kind === "email";
      }
      if (id === ref || id.startsWith(ref + "-")) return true;
      if (sources.get(id).kind === "sheet" && ref.startsWith(id + "-"))
        return true;
      // PDF schedule rows are indexed by page and row number in the application.
      return (
        sources.get(id).kind === "page" &&
        ref.startsWith(id + "-") &&
        /-p\d+-\d+$/.test(ref)
      );
    }
    function topicFor(i) {
      if (i.rule === "F1")
        return checks.claims.some(
          (c) => c.source === i.source && i.reason.includes(c.claim),
        )
          ? "claim_update"
          : "history";
      return {
        G1: "installer",
        G2: "limits",
        D2: "schedule",
        D1: "history",
        C1: "history",
        P1: "building",
        P2: "building",
        S1: "schedule",
      }[i.rule];
    }
    const topicPatterns = {
      installer: /\b(?:install\w*|subcontract\w*|fitting|trade contractor)\b/i,
      schedule:
        /\b(?:schedule|values|warehouse|locations?|sites?|addresses)\b/i,
      history: /\b(?:loss(?:es)?|claims?|experience|runs?|history|report)\b/i,
      claim_update: /\b(?:loss(?:es)?|claims?|outstanding|reserve|adjuster)\b/i,
      building:
        /\b(?:building|construction|premises|sprinkler\w*|activities|operations|occupancy|protection|use)\b/i,
      limits: /\b(?:limits?|aggregate|occurrence)\b/i,
    };
    // Only an actual, cited clarification receipt can support a past request.
    // A reply, attachment, or planned message cannot prove an outbound event.
    function checkRequest(text, finding) {
      if (!["review_response", "track_reply"].includes(finding.suggestion)) return text;
      const request = /^(?:a|the) (?:broker )?request for (?:carrier )?(loss history|claims history|loss runs|installation details|coverage limits|building details|location schedule|claim status) (?:was|has been) (?:already )?sent(?=[.,]|$)/i;
      const match = request.exec(text);
      if (!match) return text;
      const topic = {
        "loss history": "history", "claims history": "history", "loss runs": "history",
        "installation details": "installer", "coverage limits": "limits",
        "building details": "building", "location schedule": "schedule", "claim status": "claim_update",
      }[match[1].toLowerCase()];
      const receipt = finding.source_ids.some(id => {
        const source = sources.get(id);
        const d = source.details;
        return source.kind === "simulated_delivery" && d.channel === "broker" &&
          d.operation_id && d.sent && d.payload.kind === "clarify" &&
          Array.isArray(d.payload.topics) && d.payload.topics.includes(topic) &&
          d.payload.text && topicPatterns[topic].test(d.payload.text);
      });
      return receipt ? text.replace(request, match[0].replace(/sent$/i, "recorded")) : text;
    }
    const requested = new Set();
    const unreadable = evidence.sources.some((s) => s.kind === "unreadable");
    for (const f of draft.findings) {
      // The 400-character display target must never discard valid evidence.
      // Keep full sentences and check the entire text, including any overflow.
      for (const field of ["next_step", "reason"]) {
        if (f[field].length > 4096) return stop("advice_too_long");
        if (/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u202a-\u202e\u2066-\u2069]/.test(f[field])) return stop("unsafe_advice");
        f[field] = norm(f[field]);
        if (f[field].length > 1600) return stop("advice_too_long");
      }
      roles.add(f.owner_role);
      const assistant = f.owner_role === "assistant";
      const actions = assistant
        ? ["verify_evidence", "clarify", "review_response", "track_reply"]
        : ["verify_evidence", "seek_guidance", "withhold", "consider_referral"];
      if (
        !actions.includes(f.suggestion) ||
        !allowed_suggestions.includes(f.suggestion)
      )
        return stop("unavailable_action");
      if (
        !f.source_ids.length ||
        !supported(f.source_ids, sources) ||
        !supported(f.issue_ids, issues)
      )
        return stop("invalid_advice_reference");
      const linked = f.issue_ids.map((id) => issues.get(id));
      if (
        linked.some(
          (i) =>
            f.scope !== "package" && i.scope !== "both" && f.scope !== i.scope,
        )
      )
        return stop("wrong_coverage");
      const citedClaims = checks.claims.filter(
        (c) =>
          f.source_ids.includes(c.source) &&
          (f.scope === "package" || c.scope === f.scope),
      );
      // Only a labelled, reconciled identifier may pass the numeric prose
      // guard. Keep the original text for every other check and for review.
      for (const text of [f.reason, f.next_step]) {
        const named = [...text.matchAll(/\b(?:claim|loss) ([A-Za-z]{1,10}-\d{2,})\b/gi)];
        if (named.length > 1) return stop("unsafe_advice");
        let checked = text;
        if (named.length) {
          const [label, id] = named[0];
          const rows = citedClaims.filter(c => c.claim === id && c.check === "reconciled");
          if (rows.length !== 1 || (text.match(/\b(?:open|closed)\b/gi) || [])
              .some(status => status.toLowerCase() !== rows[0].status.toLowerCase()))
            return stop("unsupported_claim_status");
          checked = text.replace(label, "claim");
        }
        // Screen future passives and separately proven requests. Keep the
        // original wording for independent review and leave drafts unchanged.
        const screened = checkRequest(checked, f).replace(
          /\b(?:will|may|might|would|shall|should|could) (?:soon )?be sent\b/gi, "",
        );
        if (/\bsent\b/i.test(screened)) return stop("delivery_record");
        if (!prose(screened)) return stop("unsafe_advice");
      }
      if (
        unreadable &&
        /\b(no (?:reported )?(?:losses|claims)|loss.free|claim.free)\b/i.test(
          f.reason + " " + f.next_step,
        )
      )
        return stop("unsupported_loss_conclusion");
      if (f.suggestion === "consider_referral") {
        for (const i of linked.filter((i) => i.kind === "mandatory_referral")) {
          const ref = i.source.split(" + ")[0];
          if (
            !f.source_ids.some(
              (id) =>
                id === ref ||
                ref.startsWith(id + "-") ||
                id.startsWith(ref + "-"),
            )
          )
            return stop("missing_exception_source");
          grounds.add(i.id);
        }
      }
      if (f.suggestion === "clarify") {
        if (
          !linked.length ||
          asked.has("*") ||
          linked.some(
            (i) =>
              i.kind === "mandatory_referral" ||
              ["A1", "A2", "H1", "R1", "B1", "V1"].includes(i.rule),
          )
        )
          return stop("check_clarification");
        for (const issue of linked) {
          const topic = topicFor(issue);
          if (topic) requested.add(topic);
        }
        if (!requested.size || [...requested].some((k) => asked.has(k)))
          return stop("check_clarification");
        clarifications++;
      }
      if (linked.some((i) => !f.source_ids.some((id) => matches(i, id))))
        return stop("issue_source_mismatch");
      if (
        f.suggestion === "clarify" &&
        linked.some((i) => i.rule === "G1") &&
        !f.source_ids.some((id) => sources.get(id).kind === "email")
      )
        return stop("missing_correspondence");
      if (
        f.suggestion === "clarify" &&
        linked.some(
          (i) => i.rule === "D2" && i.reason.startsWith("Reconcile requested"),
        ) &&
        !f.source_ids.includes(checks.application)
      )
        return stop("missing_application");
      // A valid source ID alone cannot support an unrelated request.
      const proseText = f.reason + " " + f.next_step;
      const topics = linked.map(topicFor).filter(Boolean);
      if (
        topics.length &&
        topics.length === linked.length &&
        !topics.some((topic) => topicPatterns[topic].test(proseText))
      )
        return stop("issue_topic_mismatch");
      if (
        citedClaims.some((c) => c.status === "Open") &&
        /\b(?:all (?:claims|losses) (?:are |were )?closed|no (?:open |reported )?(?:claims|losses)|loss[- ]free|claim[- ]free)\b/i.test(
          proseText,
        )
      )
        return stop("unsupported_loss_conclusion");
      // A cited belief in correspondence is not an adjudicated claim status.
      // Check each assertion independently, including a second one in the same finding.
      const assertions = /\b(?:claim|loss)(?: (?:is|was|remains|still|now|confirmed|as))* (open|closed)\b/gi;
      for (const text of [f.reason, f.next_step]) {
        for (const match of text.matchAll(assertions)) {
          const status = match[1].toLowerCase();
          if (citedClaims.some((c) => c.status.toLowerCase() === status)) continue;
          const belief = /\b(client|applicant|insured|customer) (thinks|believes) (?:that )?(?:a|the) $/i.exec(text.slice(0, match.index));
          const reported = belief && new RegExp(
            "\\b" + belief[1] + " " + belief[2] + " (?:that )?(?:a|the) " + match[0] + "\\b", "i",
          );
          if (!reported || !f.source_ids.some((id) => {
            const source = sources.get(id);
            return source.kind === "email" && reported.test(norm(source.text));
          })) return stop("unsupported_claim_status");
        }
      }
      const citations = f.source_ids.map(id => {
        const src=sources.get(id);
        return {id,text:src.text || JSON.stringify(src.values || src.details || {})};
      });
      for (const field of ["reason", "next_step"]) {
        let text = checkRequest(f[field], f);
        // A comparison task asks the reviewer to check a question. It does
        // not say the broker confirmed the answer. Keep assertions intact.
        if (field === "next_step" && /^compare\b/i.test(text))
          text = text.replace(/\bto confirm (?=(?:who|whether|which)\b)/i, "to check ");
        const mismatch = grounded(text, citations);
        if (mismatch) return stop(mismatch);
      }
      const rules = [...new Set(linked.map((i) => i.rule))];
      if (f.suggestion === "consider_referral")
        rules.push(grounds.size ? "A2" : "A1");
      if (rules.some((r) => !checks.rules[r])) return stop("unknown_clause");
      findings.push({ ...f, rule_ids: rules });
    }
    if (roles.size !== 2) return stop("missing_reviewer");
    if (checks.authority.referral_grounds.some((id) => !grounds.has(id)))
      return stop("lost_exception");
    if (checks.mode === "source_review") {
      const pages = evidence.sources.filter(s=>s.kind==="page");
      if (findings.some(f => f.suggestion !== "verify_evidence") ||
        (pages.length && !findings.some(f=>pages.some(s=>f.source_ids.includes(s.source_id)))))
        return stop("unmapped_advice");
    }
    const q = draft.broker_question;
    if (q.length > 400) return stop("advice_too_long");
    if (
      clarifications !== (q ? 1 : 0) ||
      (q &&
        (!prose(q) ||
          !/^[^?]+\?$/.test(q) ||
          /\b(guide|authority|appetite|referral|approval|escalation|underwriter|permission)\b/i.test(
            q,
          )))
    )
      return stop("invalid_draft");
    if (q && ![...requested].some((topic) => topicPatterns[topic].test(q)))
      return stop("unrelated_draft");
    if (q && [...asked].some((topic) => topicPatterns[topic]?.test(q)))
      return stop("check_clarification");
    if (q) {
      const clarificationEvidence = findings.filter(f=>f.suggestion === "clarify")
        .flatMap(f=>f.source_ids.map(id=>({id, text:sources.get(id).text || JSON.stringify(sources.get(id).values || {})})));
      const mismatch = materialMismatch(q, clarificationEvidence);
      if (mismatch) return stop(mismatch);
    }
    // The agent cannot replace the checks, omit a rule finding or nominate a decision maker.
    const handoff = {
      status: "awaiting_human_review",
      request_source: draft.request_source,
      request_excerpt: request,
      findings,
      unsent_broker_question: q,
      revision: evidence.revision,
      subject: evidence.subject,
      checks,
    };
    return {
      run_ref: gate.run_ref,
      ready: true,
      reason: "human_review_only",
      handoff: JSON.stringify(handoff),
    };
  } catch (err) {
    return stop("malformed_advice");
  }
}
