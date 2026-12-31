// This function runs unchanged in the SuperFlow Code node and during local replay.
// It only produces advice inputs. The application independently checks the current case.
function checkEvidence(trigger, output, schema) {
  const stop = (reason) => ({
    can_prepare: false,
    reason,
    brief_input: "",
    run_ref: trigger.run_ref || "",
  });
  function conforms(value, spec) {
    if (spec.type === "array")
      return (
        Array.isArray(value) && value.every((v) => conforms(v, spec.items))
      );
    if (spec.type === "object") {
      return (
        value !== null &&
        typeof value === "object" &&
        !Array.isArray(value) &&
        Object.keys(value).length === spec.required.length &&
        spec.required.every(
          (k) =>
            Object.prototype.hasOwnProperty.call(value, k) &&
            conforms(value[k], spec.properties[k]),
        )
      );
    }
    return (
      spec.type === "string" &&
      typeof value === "string" &&
      (!spec.enum || spec.enum.includes(value))
    );
  }
  function refs(ids, lookup) {
    return (
      ids.length > 0 &&
      new Set(ids).size === ids.length &&
      ids.every((id) => lookup.has(id))
    );
  }
  function amounts(text) {
    const pattern =
      /(?:USD\s*|\$\s*)?(-?\d[\d,]*(?:\.\d+)?)\s*(million\b|thousand\b|[mk]\b)?/gi;
    const result = [];
    let match;
    while ((match = pattern.exec(text))) {
      const scale = (match[2] || "").toLowerCase();
      const n =
        Number(match[1].replace(/,/g, "")) *
        (scale.startsWith("m") ? 1000000 : scale ? 1000 : 1);
      const before = text.slice(Math.max(0, match.index - 24), match.index);
      const moneyLabel =
        /(?:paid|outstanding|incurred|building|contents|sales|stock)[: ]+$/i.test(
          before,
        );
      if (
        /USD|\$/i.test(match[0]) ||
        scale ||
        Math.abs(n) >= 10000 ||
        (moneyLabel && !/building[: ]+$/i.test(before))
      )
        result.push(n);
    }
    return result;
  }
  try {
    const reader = JSON.parse(typeof output === "string" ? output : JSON.stringify(output));
    const packet = JSON.parse(trigger.reader_input);
    const checks = JSON.parse(trigger.checks);
    if (
      !trigger.run_ref ||
      !checks.guide ||
      checks.authority.decision !== "human_only" ||
      (packet.policy_pending === true
        ? packet.mode !== "source_review" || checks.mode !== "source_review" ||
          Object.keys(checks.rules).length > 0 || Object.keys(checks.authority.limits_usd).length > 0
        : !checks.rules.A1 || !checks.rules.A2 || !checks.rules.C1)
    )
      return stop("missing_checks");
    if (!conforms(reader, schema) || !reader.observations.length)
      return stop("invalid_reader");
    const sources = new Map(packet.sources.map((s) => [s.source_id, s]));
    if (
      sources.size !== packet.sources.length ||
      sources.size !== reader.sources.length ||
      !refs(
        reader.sources.map((s) => s.source_id),
        sources,
      )
    )
      return stop("manifest_mismatch");
    for (const s of reader.sources) {
      const original = sources.get(s.source_id);
      if (
        original.kind === "unreadable"
          ? s.state !== "unreadable"
          : s.state !== "read"
      )
        return stop("check_source_access");
    }
    // Metadata and report footers cannot support a question or a finding.
    // Omit only exact, independently attributable duplicates. Keep checking
    // every listed claim and every building, even when a footer is present.
    const omitted = new Set();
    function additionalOnly(obs, source) {
      if (source.kind !== "page" || obs.state !== "stated" ||
          !["property", "gl"].includes(obs.scope) ||
          !/^loss experience$/i.test(obs.field.trim()) ||
          !/^other claims[: ]+none reported(?: during the stated period)?[.]?$/i.test(obs.value.trim()))
        return false;
      // An attributed report date is metadata, never proof of claim status.
      if (obs.as_of && !source.text.split(/\r?\n/).some(line =>
        /^(?:Issue|Valuation) date /i.test(line) &&
        line.replace(/^(?:Issue|Valuation) date /i, "").trim() === obs.as_of)) return false;
      const claims = checks.claims.filter(c =>
        c.source === source.source_id && c.scope === obs.scope);
      let scope = null, listed = false;
      for (const line of source.text.split(/\r?\n/)) {
        const heading = /^\d+\s+(PROPERTY|GENERAL LIABILITY)$/.exec(line.trim());
        if (heading) {
          scope = heading[1] === "PROPERTY" ? "property" : "gl";
          listed = false;
        } else if (scope === obs.scope) {
          const match = /^Claim (\S+) /.exec(line);
          if (match && claims.some(c => c.claim === match[1])) listed = true;
          if (listed && line.trim() === obs.value.trim()) return true;
        }
      }
      return false;
    }
    const foundClaims = new Set();
    const seen = new Set(),
      covered = new Set(),
      rows = new Set();
    for (const obs of reader.observations) {
      if (
        !obs.id.trim() ||
        !obs.field.trim() ||
        seen.has(obs.id) ||
        !refs(obs.source_refs, sources)
      )
        return stop("invalid_reference");
      seen.add(obs.id);
      const cited = obs.source_refs.map((id) => sources.get(id));
      if (
        cited.every((s) => s.kind === "unreadable") &&
        obs.state !== "unreadable" &&
        obs.state !== "missing"
      )
        return stop("unreadable_claim");

      if (checks.mode === "source_review") {
        // Only literal excerpts are admissible for an unfamiliar document.
        const clean = (s) => s.trim().replace(/\s+/g, " ");
        const source=cited[0];
        if(cited.length!==1 || !source.text || !clean(obs.value)) return stop("unsupported_excerpt");
        if (!clean(source.text).includes(clean(obs.value))) {
          // Permit separators only between complete adjacent original lines.
          // Resolve back to the source itself, never synthesize or skip words.
          const lines = source.text.split(/\r?\n/);
          const fragments = obs.value.split(/\s+\/\s+/).map(clean);
          const start = lines.findIndex((_,i) => fragments.every((s,j) =>
            s && i+j < lines.length && clean(lines[i+j]) === s));
          if (fragments.length < 2 || start < 0) return stop("unsupported_excerpt");
          obs.value = lines.slice(start,start+fragments.length).join("\n");
        }
        Object.assign(obs,{subject:source.source_id,field:"source excerpt",unit:"",as_of:"",scope:"request",state:"stated"});
        continue;
      }
      // Outbound messages are already in the packet for question tracking.
      // A request for claims records is never carrier evidence. Discard its
      // duplicate observation and reject attempts to mix it with evidence.
      if (cited.some(s => s.kind === "simulated_delivery")) {
        if (cited.length !== 1) return stop("unsupported_correspondence");
        omitted.add(obs.id);
        continue;
      }
      // A sheet alias may identify exactly one row. Still validate every
      // address, amount, column and building below against the original row.
      if (obs.field==="building" && cited.length===1 && cited[0].kind==="sheet" &&
          obs.subject===cited[0].source_id) {
        const rowsOnSheet=packet.sources.filter(s=>s.kind==="row" && s.parent===obs.subject);
        if(rowsOnSheet.length===1) {
          cited[0]=rowsOnSheet[0];
          obs.source_refs=[cited[0].source_id];
          covered.add(cited[0].source_id);
        }
      }
      const rowRefs = cited.filter((s) => s.kind === "row");
      const value = obs.value;
      const passages = cited.map(s => ({id:s.source_id, text:s.text || JSON.stringify(s.values || s.cells || {})}));
      const mismatch = materialMismatch(value, passages);
      if (mismatch) return stop(mismatch);
      if (/\b(?:coverages?|lines? requested|requested lines?|insurance request)\b/i.test(obs.field)) {
        // Each material coverage term must occur in the same exhibit.
        const terms = s => s.toLowerCase().replace(/\bgl\b/g,"general liability")
          .replace(/\b(&|and)\b/g, " ").match(/[a-z]{3,}/g) || [];
        const words = terms(value).filter(w=>!/^(?:and|the|for|with|from|per|are|both|each|requested|request|limits?|coverage|basis|including|only|plus|commercial)$/.test(w));
        if (!passages.some(p => {
          const tokens = new Set(terms(p.text));
          return words.every(w=>tokens.has(w));
        })) return stop("coverage_mismatch");
      }
      // Keep the source wording and polarity for dates and installation.
      // Never let the language model replace a date or swap the named party.
      if (obs.state === "stated" && /\b(term|inception|expiration|effective date|install\w*)\b/i.test(obs.field)) {
        const literal = s => s.toLowerCase().replace(/:/g," ").replace(/\s+/g," ").trim();
        if (!value.trim() || !cited.some(s => s.text && literal(s.text).includes(literal(value))))
          return stop("unverified_observation");
      }
      if (/€|£|\b(EUR|GBP|CAD|INR|AUD)\b/i.test(value + " " + obs.unit))
        return stop("unsupported_currency");
      const sheet = cited.find((s) => s.kind === "sheet");
      // An empty sheet pointer carries no facts. Omit only that pointer.
      // Every actual schedule row is still mandatory and checked below.
      if (sheet && cited.length === 1 && obs.subject === sheet.source_id &&
          obs.field === "document note" && obs.state === "ambiguous" &&
          obs.scope === "request" && !value && !obs.unit && !obs.as_of) {
        omitted.add(obs.id);
        continue;
      }
      if (sheet && !rowRefs.length && cited.length === 1) {
        const totals = checks.schedules[sheet.source_id];
        for (const pair of [
          ["sites", totals.sites],
          ["buildings", totals.buildings],
        ]) {
          const count = new RegExp(
            "(?:^|\\s)(\\d+) (?:distinct )?" +
              pair[0] +
              "\\b|" +
              "(?:distinct )?" +
              pair[0] +
              "[: ]+(\\d+)\\b",
            "i",
          ).exec(value);
          if (count && Number(count[1] || count[2]) !== pair[1])
            return stop("inventory_mismatch");
        }
      }
      if (cited.length === 1 && obs.subject === cited[0].source_id &&
          !obs.unit && obs.state === "stated") {
        const scopeNote = sheet && sheet.checked_sheet_inventory?.scope;
        if ((!obs.as_of && scopeNote && /^document note$/i.test(obs.field.trim()) &&
            value.trim() === scopeNote) || additionalOnly(obs, cited[0])) {
          omitted.add(obs.id);
          continue;
        }
      }
      if (/^(?:broker statement|document note)$/i.test(obs.field.trim())) {
        // Only immutable source text can enter a disputed note. A document
        // pointer is never presented as a statement by the broker.
        const source = cited[0];
        if (
          cited.length !== 1 ||
          !["email", "page"].includes(source.kind) ||
          !source.text.trim() ||
          !(obs.state === "ambiguous" || (obs.state === "stated" && source.kind === "page" && /^document note$/i.test(obs.field.trim()))) ||
          (source.kind === "page" && value.trim() && !/^document note$/i.test(obs.field.trim()))
        )
          return stop("unsupported_correspondence");
        Object.assign(obs, {
          field: source.kind === "email" ? "broker statement" : "document note",
          value: source.text.trim(), state:"ambiguous",
          subject: source.source_id,
          unit: "",
          scope: "request",
          as_of: "",
        });
        continue;
      }
      const nums = amounts(
        rowRefs.length
          ? value
              .split(/\s+\/\s+/)
              .slice(5)
              .join(" / ") || value
          : value,
      );
      // Bind each claim to its own page, status and labelled amounts. A
      // collection of the right numbers in the wrong fields is still wrong.
      const claimText = obs.field + " " + obs.subject + " " + value;
      const label = /\bproperty claims?\b/i.test(claimText)
        ? "property"
        : /\b(?:general liability|gl) claims?\b/i.test(claimText)
          ? "gl"
          : null;
      const scope = obs.scope === "both" ? label : obs.scope;
      if (label && label !== scope) return stop("claim_scope_mismatch");
      if (
        /\b(?:claims? none|no (?:reported )?(?:losses|claims))\b/i.test(
          value,
        ) &&
        checks.claims.some(
          (c) =>
            obs.source_refs.includes(c.source) &&
            (!scope || scope === "request" || scope === c.scope),
        )
      )
        return stop("conflicting_absence");
      const named = checks.claims.filter(
        (c) =>
          obs.source_refs.includes(c.source) &&
          claimText.split(/[^a-zA-Z0-9_-]+/).includes(c.claim),
      );
      if (named.length > 1) return stop("ambiguous_claim");
      if (named.length) {
        const c = named[0],
          key = c.source + "/" + c.claim;
        if (scope && scope !== c.scope) return stop("claim_scope_mismatch");
        const statuses = value.match(/\b(open|closed)\b/gi) || [];
        if (
          statuses.length !== 1 ||
          statuses[0].toLowerCase() !== c.status.toLowerCase() ||
          /\b(?:not|never|possibly|unconfirmed)\s+(?:open|closed)\b/i.test(
            value,
          )
        )
          return stop("claim_status_mismatch");
        if (foundClaims.has(key) || cited.length !== 1)
          return stop("ambiguous_claim");
        for (const field of ["paid", "outstanding", "incurred"]) {
          const hits = [
            ...value.matchAll(
              new RegExp(
                "\\b" +
                  field +
                  "(?:\\s+amount)?\\s*[:=]?\\s*(?:USD\\s*|\\$\\s*)?(-?\\d[\\d,]*(?:\\.\\d+)?)",
                "gi",
              ),
            ),
          ];
          if (
            hits.length !== 1 ||
            Number(hits[0][1].replace(/,/g, "")) !== c[field]
          )
            return stop("claim_amount_mismatch");
        }
        if (nums.some((n) => ![c.paid, c.outstanding, c.incurred].includes(n)))
          return stop("claim_amount_mismatch");
        foundClaims.add(key);
      } else if (
        /^claim$/i.test(obs.field.trim()) &&
        /\b(open|closed|paid|incurred)\b/i.test(value)
      ) {
        // A supplement may mention an incident without establishing its
        // balances. Discard a duplicate attribution only if a separate,
        // identical carrier row must independently pass every check above.
        const page = cited[0];
        const matches = checks.claims.filter(c => c.check === "reconciled" &&
          c.scope === scope && c.source !== page.source_id &&
          value.startsWith(c.claim + " / ") &&
          page.text?.split(/[^a-zA-Z0-9_-]+/).includes(c.claim));
        if (matches.length !== 1 || cited.length !== 1 || page.kind !== "page" ||
            obs.subject !== page.source_id || obs.state !== "stated" || obs.as_of ||
            /\b(open|closed|paid|outstanding|incurred)\b/i.test(page.text) ||
            !reader.observations.some(other =>
              other.source_refs.length === 1 && other.source_refs[0] === matches[0].source &&
              other.field === "claim" && other.subject === matches[0].claim &&
              other.scope === obs.scope && other.state === obs.state &&
              other.unit === obs.unit && other.value === value))
          return stop("unknown_claim");
        omitted.add(obs.id);
        continue;
      }
      if (rowRefs.length) {
        if (cited.length !== 1 || rows.has(rowRefs[0].source_id))
          return stop("ambiguous_amount");
        // When the sole cited row is exact, expand its own sheet alias only.
        if (obs.subject === rowRefs[0].parent) obs.subject = rowRefs[0].source_id;
        const row = rowRefs[0].values;
        const expected = [row.building_usd, row.contents_usd].filter(
          (n) => n !== null,
        );
        if (
          nums.length !== expected.length ||
          nums.some((n, i) => n !== expected[i])
        )
          return stop("row_amount_mismatch");
        const normalize = (x) =>
          String(x ?? "missing")
            .trim()
            .toLowerCase()
            .replace(/\s+/g, " ");
        const parts = value.split(/\s+\/\s+/).map(normalize);
        if (parts[2] !== normalize(row.address))
          return stop("row_address_mismatch");
        if (
          parts.length !== 7 ||
          parts[0] !== "site " + normalize(row.site) ||
          parts[1] !== "building " + normalize(row.building) ||
          parts[3] !== normalize(row.construction) ||
          parts[4] !== "sprinklered " + normalize(row.sprinklered) ||
          obs.subject !== rowRefs[0].source_id ||
          obs.unit !== "USD" ||
          obs.field !== "building"
        )
          return stop("row_fact_mismatch");
        for (const [pos, name, amount] of [
          [5, "building", row.building_usd],
          [6, "contents", row.contents_usd],
        ]) {
          const prefix = name + " usd ";
          const number = parts[pos].slice(prefix.length);
          if (
            !parts[pos].startsWith(prefix) ||
            (amount === null
              ? number !== "missing"
              : !/^\d+(?:\.\d{1,2})?$/.test(number) ||
                Number(number) !== amount)
          )
            return stop("row_amount_mismatch");
        }
        rows.add(rowRefs[0].source_id);
      } else if (
        !named.length &&
        (nums.length || (obs.unit === "USD" && /^\d+$/.test(value)))
      ) {
        if (rowRefs.length) return stop("ambiguous_amount");
        const allowed = cited.flatMap((s) => amounts(s.text || ""));
        if (!nums.length) nums.push(Number(value));
        if (nums.some((n) => !allowed.includes(n)))
          return stop("unsupported_amount");
      }
    }
    for (const obs of reader.observations) {
      if (!omitted.has(obs.id)) obs.source_refs.forEach(id => covered.add(id));
    }
    for (const s of packet.sources) {
      if (s.kind === "row" && !rows.has(s.source_id))
        return stop("missing_row");
      if (
        (s.kind === "email" || s.kind === "page") &&
        !covered.has(s.source_id)
      )
        return stop("missing_source_read");
    }
    if (checks.claims.some((c) => !foundClaims.has(c.source + "/" + c.claim)))
      return stop("missing_claim");
    if (omitted.size) {
      reader.observations = reader.observations.filter(o => !omitted.has(o.id));
      if (!reader.observations.length) return stop("invalid_reader");
      for (const id of omitted) seen.delete(id);
    }
    const prior = new Set(
      packet.sources
        .filter(
          (s) =>
            s.kind === "simulated_delivery" && s.details.channel === "broker",
        )
        .map((s) => s.details.operation_id),
    );
    for (const q of reader.questions) {
      if (
        !refs(q.observation_ids, seen) ||
        (q.prior_question_id && !prior.has(q.prior_question_id))
      )
        return stop("invalid_question");
    }
    // Give the Preparer a bounded join from business checks to actual
    // source IDs. File-level references may have page-level evidence only.
    const valid_source_ids = packet.sources.map((s) => s.source_id);
    const issue_links = checks.issues.map(({ id, scope, source }) => {
      const ref = source.split(" + ")[0];
      const exact = valid_source_ids.includes(ref);
      return {
        id,
        scope: scope === "both" ? "package" : scope,
        primary_sources: valid_source_ids.filter((key) =>
          exact
            ? key === ref
            : key.startsWith(ref + "-") ||
              (ref.startsWith(key + "-") && /-p\d+-\d+$/.test(ref)),
        ),
      };
    });
    const brief = {
      valid_source_ids,
      issue_links,
      priorities: [
        "Resolve contradictory or incomplete evidence before relying on amounts.",
        "Address mandatory referral grounds for the underwriter. Keep decisions human.",
        "For each linked issue cite the specific source in checks.issues, including its page or schedule row. Cite both application and email for installation conflicts.",
        "Check clarification_state by topic. Do not repeat a pending or verified request. Separate answered evidence from items awaiting confirmation.",
        "Give the reviewer one specific next step, why it matters and what is still unknown. Never repeat broker requests just to fill a finding.",
      ],
      contract:
        "Use checks for amounts, authority and rules. Reader interpretations and answers need human verification. Preserve unresolved evidence. No permission to decide or send.",
      checks,
      evidence: packet,
      unverified_reader: reader,
      allowed_suggestions: checks.mode === "source_review" ? ["verify_evidence"] : [
        "verify_evidence",
        "clarify",
        "seek_guidance",
        "track_reply",
        "review_response",
        "withhold",
      ],
    };
    if (
      checks.authority.referral_grounds.length ||
      ["senior", "at_least_senior", "cuo"].includes(
        checks.authority.verified_amount_band,
      )
    )
      brief.allowed_suggestions.push("consider_referral");
    // Keep the full gate for replay, recommendations and audit. Send the
    // model only one copy of each original page. An exact duplicate text
    // is represented by a pointer to its own source, never to a prior case.
    const fields = ["id","source_refs","field","subject","scope","state","value","unit","as_of"];
    const email = packet.sources.find(s => s.kind === "email");
    const request_passages = requestPassages(email?.text || "");
    const modelReader = {
      questions: reader.questions,
      sources: reader.sources,
      fields,
      rows: reader.observations.map(obs => fields.map(key => {
        if (key === "value" && obs.source_refs.length === 1 && obs.value.length > 100) {
          const src = sources.get(obs.source_refs[0]);
          if (src.text?.trim() === obs.value) return {full_text_of:src.source_id};
        }
        return obs[key];
      })),
    };
    return {
      can_prepare: true,
      preparer_input: JSON.stringify({...brief, request_passages, unverified_reader:modelReader}),
      reason: "checked_for_preparation",
      brief_input: JSON.stringify(brief),
      run_ref: trigger.run_ref,
    };
  } catch (error) {
    return stop("invalid_input");
  }
}
