// Shared between the Studio Code node and local verification. Never return rejected text.
function checkAnswer(trigger, output) {
  const stop = (reason) => ({
    supported: false,
    reason,
    answer: "",
    run_ref: trigger.run_ref,
  });
  const exact = (obj, keys) =>
    obj &&
    typeof obj === "object" &&
    Object.keys(obj).length === keys.length &&
    keys.every((k) => Object.prototype.hasOwnProperty.call(obj, k));
  const clean = (s) =>
    typeof s === "string" &&
    s.trim() &&
    !/[\u0000-\u0008\u000b-\u001f\u202a-\u202e\u2066-\u2069]/.test(s);
  const numbers = (s) =>
    s.match(/\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:million|thousand|[mk%])\b)?/gi) ||
    [];
  // Require a local match for material predicates, independently of the
  // language model. Ambiguity goes to the human with no rejected prose.
  function conflict(a, refs) {
    const quotes = a.citations.map((c) => c.quote);
    const answer = a.explanation;
    const states = (text) => {
      const found = new Set();
      for (const hit of text.matchAll(/\b(?:open|closed)\b/gi)) {
        const before = text.slice(Math.max(0, hit.index - 70), hit.index);
        // Opening an attachment is a document operation, not a claim state.
        // Exclude it from BOTH evidence and assertions, so a failed file read
        // cannot be cited to establish an open loss.
        if (
          hit[0].toLowerCase() === "open" &&
          /\b(?:could not|couldn['’]t|cannot|can['’]t|unable to|failed to) $/i.test(before) &&
          /^ (?:the |this |that )?(?:attachment|file|report|pdf|claims? (?:file|history|report)|[\w.-]+\.pdf)\b/i.test(
            text.slice(hit.index + hit[0].length),
          )
        )
          continue;
        // A statement about outstanding confirmation is not an assertion
        // of a new status. Do not count it as proof of either status.
        if (
          /\b(?:has not confirmed|hasn’t confirmed|hasn't confirmed|cannot confirm|did not confirm)\s+(?:that )?(?:the )?(?:claim|file|it)\s+(?:was|is|has)\s+$/i.test(
            before,
          )
        )
          continue;
        if (
          !/\b(?:not|no|never|possibly|might be|(?:may|might|could) have|whether|unconfirmed|cannot confirm)\s+(?:yet\s+)?$/i.test(
            before,
          )
        )
          found.add(hit[0].toLowerCase());
      }
      return found;
    };
    const ids = (s) => s.match(/\b[A-Z]{1,8}-\d{2,}\b/g) || [];
    if (
      /\b(?:not confirmed|unconfirmed|cannot confirm|hasn't confirmed|hasn’t confirmed)\b/i.test(
        answer,
      ) &&
      /\b(?:claim|closure|closed|carrier)\b/i.test(answer) &&
      !quotes.some((q) =>
        /\b(?:not confirmed|unconfirmed|cannot confirm|hasn't confirmed|hasn’t confirmed|may have|might have|awaiting confirmation)\b/i.test(
          q,
        ),
      )
    )
      return "unverified_uncertainty";
    const unique = new Set(
      a.citations.map((c) => JSON.stringify([c.id, c.quote])),
    );
    if (unique.size !== a.citations.length) return "duplicate_citation";
    for (const claim of answer.split(/(?<=[.!?])\s+|\n/)) {
      if (
        /\b(?:open,? (?:and )?not closed|closed,? (?:and )?not open)\b/i.test(
          claim,
        ) ||
        /\b(?:claims?|loss(?:es)?|reserves?|adjuster)\b/i.test(claim) ||
        ids(claim).length ||
        /^(?:it|that|this) (?:is|remains|was) (?:open|closed)\b/i.test(claim)
      ) {
        const named = ids(claim);
        const assertions = states(claim);
        if (assertions.size > 1 || (assertions.size && named.length > 1))
          return "ambiguous_status";
        for (const status of assertions) {
          if (
            !a.citations.some((c) => {
              const s = states(c.quote);
              if (
                s.size !== 1 ||
                !s.has(status) ||
                !named.every((id) => ids(c.quote).includes(id))
              )
                return false;
              // A clipped quote must not remove a negation.
              const text = refs.get(c.id),
                pos = text.indexOf(c.quote);
              if (pos !== text.lastIndexOf(c.quote)) return false;
              const surrounding =
                text
                  .slice(Math.max(0, pos - 70), pos)
                  .split(/[.!?]\s+|\n/)
                  .pop() + c.quote;
              return (
                states(surrounding).size === 1 &&
                states(surrounding).has(status) &&
                (/\b(?:claim|claims|loss|losses|status|reserve|adjuster)\b/i.test(
                  surrounding,
                ) ||
                  ids(c.quote).length === 1)
              );
            })
          )
            return "claim_status";
        }
        if (
          /\b(?:no (?:open |reported )?(?:losses|claims)|claim[- ]free|loss[- ]free|all claims (?:are )?closed)\b/i.test(
            claim,
          ) &&
          (!quotes.some((q) =>
            q
              .toLowerCase()
              .includes(claim.trim().replace(/[.]$/, "").toLowerCase()),
          ) ||
            quotes.some((q) => states(q).has("open")))
        )
          return "unsupported_absence";
      }
      if (
        /\b(?:not|never)\s+(?:yet\s+)?(?:open|closed)\b/i.test(claim) &&
        !/\b(?:open,? (?:and )?not closed|closed,? (?:and )?not open)\b/i.test(
          claim,
        ) &&
        !quotes.some((q) =>
          q.toLowerCase().includes(claim.toLowerCase().replace(/[.]$/, "")),
        )
      )
        return "negation";
      if (
        /\b(?:is|was|are|were)\s+(?:fully\s+|not\s+)?(?:un)?sprinklered\b/i.test(
          claim,
        )
      ) {
        const missing = (s) =>
          /\b(?:unsprinklered|not (?:fully )?sprinklered|sprinklered[: ]+no|no (?:automatic |fire )?sprinklers)\b/i.test(
            s,
          );
        if (
          !quotes.some(
            (q) => /sprinkler/i.test(q) && missing(q) === missing(claim),
          )
        )
          return "protection";
      }
    }
    const pairs = (text) =>
      [
        ...text.matchAll(
          /\b(paid|outstanding|incurred|reserve|subtotal|building|contents)(?:\s+amount)?\s*(?:is|of|was|:|=)?\s*(?:USD\s*|\$\s*)(\d[\d,]*(?:\.\d+)?)/gi,
        ),
      ].map((m) => m[1].toLowerCase() + "=" + m[2].replace(/,/g, ""));
    const observed = new Set(quotes.flatMap(pairs));
    for (const quote of quotes) {
      for (const m of quote.matchAll(
        /\bpaid\s*\/\s*outstanding\s+\$([\d,]+)\s*\/\s*\$([\d,]+)/gi,
      )) {
        observed.add("paid=" + m[1].replace(/,/g, ""));
        observed.add("outstanding=" + m[2].replace(/,/g, ""));
      }
    }
    // Keep the source field in the citation, even when the source uses
    // label-and-value text rather than a monetary symbol.
    for (const q of quotes) {
      for (const m of q.matchAll(
        /\b(paid|outstanding|incurred|reserve|subtotal|building|contents)(?:\s+usd)?[: ]+([\d,]+(?:\.\d+)?)/gi,
      ))
        observed.add(m[1].toLowerCase() + "=" + m[2].replace(/,/g, ""));
    }
    if (pairs(answer).some((x) => !observed.has(x))) return "amount_basis";
    if (
      /\b(?:I|we)(?:'ve|’ve| have| already| just)?\s+(?:issued|notified|contacted|forwarded|recorded|submitted|updated|processed|changed|assigned|transferred|authorized|authorised|released)\b/i.test(
        answer,
      )
    )
      return "action";
    if (
      /\b(?:approved|declined|bound|issued|was referred|has been referred|sent (?:the|a) (?:email|reply|response))\b/i.test(
        answer,
      ) &&
      !a.citations.some((c) => c.id === "work" || c.id.startsWith("event-"))
    )
      return "decision_record";
    if (
      a.citations.every((c) => c.id.startsWith("finding-")) &&
      !/\b(?:suggest|recommend|agent|finding)/i.test(answer)
    )
      return "suggestion_only";
    if (
      /\b(?:previously|changed from|compared (?:to|with)|increased from|decreased from)\b/i.test(
        answer,
      ) &&
      new Set(a.citations.map((c) => c.id)).size < 2 &&
      !quotes.some((q) => /revision \d+ to revision \d+/i.test(q))
    )
      return "comparison";
    return "";
  }
  try {
    const packet = JSON.parse(trigger.question_input);
    const a = JSON.parse(
      typeof output === "string" ? output : JSON.stringify(output),
    );
    if (
      !trigger.run_ref ||
      !exact(a, ["status", "explanation", "citations"]) ||
      !Array.isArray(a.citations)
    )
      return stop("invalid");
    if (a.status === "insufficient") return stop("insufficient");
    if (
      a.status !== "supported" ||
      !clean(a.explanation) ||
      a.explanation.length > 600 ||
      !a.citations.length ||
      a.citations.length > 5
    )
      return stop("invalid");
    // Resolve references against the exact input that the application
    // replays. Never repair a fabricated quote, borrow from another source
    // or allow a passage locator to escape into the user-facing answer.
    const lookup = new Map(packet.sources.map((s) => [s.id, s.passages]));
    const refs = new Map(
      packet.sources.map((s) => [
        s.id,
        s.passages
          ? Object.keys(s.passages)
              .sort((a, b) => Number(a.slice(1)) - Number(b.slice(1)))
              .map((k) => s.passages[k])
              .join("")
          : s.text,
      ]),
    );
    for (const c of a.citations) {
      if (typeof c?.quote !== "string") return stop("citation");
      if (!c.quote.startsWith("@")) continue;
      const passages = lookup.get(c.id);
      if (
        !/^@[1-9]\d*$/.test(c.quote) ||
        !passages ||
        !Object.prototype.hasOwnProperty.call(passages, c.quote)
      )
        return stop("citation");
      c.quote = passages[c.quote].trim();
    }
    if (
      refs.size !== packet.sources.length ||
      a.citations.some(
        (c) =>
          !exact(c, ["id", "quote"]) ||
          !refs.has(c.id) ||
          !clean(c.quote) ||
          c.quote.trim().length < 6 ||
          c.quote.length > 240 ||
          !refs.get(c.id).includes(c.quote),
      )
    )
      return stop("citation");
    const support = new Set(a.citations.flatMap((c) => numbers(c.quote)));
    // A spelled-out count supports only the same count and unit, never
    // a bare numeral, monetary value, date, identifier or different unit.
    const cardinal = ["zero","one","two","three","four","five","six","seven","eight","nine","ten","eleven","twelve"];
    const numericText = a.explanation.replace(
      /(^|[\s(])(\d{1,2}) (warehouses?|buildings?|sites?|locations?)\b/gi,
      (match, prefix, n, unit, offset, text) => {
        if (!cardinal[n] || /(?:[$€£]|\bUSD)\s*$/i.test(text.slice(0, offset))) return match;
        const literal = new RegExp("\\b" + cardinal[n] + " " + unit + "\\b", "i");
        return a.citations.some(c => literal.test(c.quote)) ? prefix + cardinal[n] + " " + unit : match;
      },
    );
    if (numbers(numericText).some((n) => !support.has(n)))
      return stop("number");
    if (
      /\b(?:I|we) (?:have |will )?(?:sent|emailed|approved?|quot(?:e|ed)|declin(?:e|ed)|referr?e?d?|bound|bind)\b|\b(?:you|they|we) (?:can|may|should|must) (?:quote|decline|bind|approve)\b|^(?:quote|decline|refer|approve|bind)\b/i.test(
        a.explanation.trim(),
      )
    )
      return stop("action");
    if (
      /\b(?:authority|can .*quote|referral|refer|appetite|limit of authority)\b/i.test(
        packet.question,
      ) &&
      !a.citations.some((c) => c.id.startsWith("guide-"))
    )
      return stop("guide");
    // The existence of an event, menu option or pending task does not establish an outcome.
    for (const sentence of a.explanation.split(/(?<=[.!?])\s+|\n/)) {
      const action = /\b(?:was|were|has been|have been|is|are|already)\s+(?:already\s+)?(quoted|declined|referred|approved|bound)\b/i.exec(sentence);
      if (!action) continue;
      const verb = { quoted: "quote", declined: "decline", referred: "refer", approved: "approve", bound: "bind" }[action[1].toLowerCase()];
      const proof = new RegExp("^(?:action|outcome):\\s*" + verb + "\\s*$", "im");
      const lines = [/\bproperty\b/i.test(sentence) && "property", /\b(?:gl|general liability)\b/i.test(sentence) && "gl"].filter(Boolean);
      if (!a.citations.some(c => {
        const event = refs.get(c.id);
        if (!/^event-\d+$/.test(c.id) || !proof.test(c.quote) ||
            !/^kind:\s*decision\s*$/im.test(event)) return false;
        // Only the actual decision field is authoritative, never another
        // occurrence of an action label inside a human note.
        if (event.match(/^action:/gim)?.length !== 1 || event.match(/^line:/gim)?.length !== 1) return false;
        const recorded = /^line:\s*(gl|property|package)\s*$/im.exec(event);
        return !lines.length || (recorded && lines.every(line => line === recorded[1] || recorded[1] === "package"));
      })) return stop("decision_record");
    }
    const mismatch = conflict(a, refs);
    if (mismatch) return stop(mismatch);
    const problem = grounded(a.explanation, a.citations.map(c => {
      const source = refs.get(c.id);
      // Include omitted negation and subject when a model quotes a substring.
      const spans = source.split(/(?<=[.!?])\s+|\n/).filter(s => s.includes(c.quote));
      return {id:c.id, text:spans.length ? spans.join(". ") : c.quote};
    }));
    if (problem) return stop(problem);
    return {
      supported: true,
      reason: "checked",
      answer: JSON.stringify(a),
      run_ref: trigger.run_ref,
    };
  } catch (_) {
    return stop("invalid");
  }
}
