// Match material premises within one cited clause. State codes are recognized
// only as uppercase postal tokens to avoid treating "in" or "or" as locations.
function materialMismatch(text, passages) {
  const names = "alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|west virginia|wisconsin|wyoming|district of columbia".split("|");
  const codes = "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split(" ");
  const states = s => [...s.matchAll(new RegExp("\\b(" + names.join("|") + ")\\b","gi"))].map(m=>names.indexOf(m[0].toLowerCase()))
    .concat([...s.matchAll(/\b[A-Z]{2}\b/g)].map(m=>codes.indexOf(m[0])).filter(i=>i>=0));
  const split = s => s.split(/(?<=[.!?;])\s+|[\r\n]+|\s+(?:but|whereas|however)\s+/i);
  const pieces = passages.flatMap(p=>split(p.text));
  const uncertain = s => /\b(?:no|not|never|unverified|without|unclear|unconfirmed|may|might|could|if|possibly|pending|believes?|think|expects?|plans?|awaiting)\b|n['’]t\b|\?/i.test(s);
  const signed = s => /\b(?:signed|executed)\b/i.test(s) && /\b(?:contract|agreement|work order)\b/i.test(s);
  const signer = s => {
    const actor = /\b(applicant|insured|customer|client|policyholder)s?\s+(?:(?:has|have|already|had|also)\s+){0,3}(?:signed|executed)\b/i.exec(s)?.[1] ||
      /\b(?:signed|executed) by (?:the )?(applicant|insured|customer|client|policyholder)s?\b/i.exec(s)?.[1];
    return actor ? (/customer|client/i.test(actor) ? "customer" : "insured") : "";
  };
  const subject = s => /\b(?:warehouse|building|site|location|facility|premises|property|depot)s?\b/i.test(s);
  for (const clause of split(text)) {
    const regions = states(clause);
    if (regions.length && (subject(clause) || /\b(?:located|based|situated|address)\b/i.test(clause))) {
      for (const region of regions) {
        if (!pieces.some(s=>states(s).includes(region) && (subject(s) || /\b(?:located|based|situated|address)\b/i.test(s) || /,\s*[A-Za-z ]+ [A-Z]{2}\b/.test(s))
            && uncertain(s)===uncertain(clause)
            && (!/\bwarehouse/i.test(clause) || !/\b(?:office|store|depot)\b/i.test(s) || /\bwarehouse/i.test(s))))
          return "location_mismatch";
      }
    }
    if (signed(clause) && !/^(?:please |can you )?(?:confirm|ask|check|verify|determine|clarify) (?:whether|if)\b/i.test(clause.trim())) {
      const actor = signer(clause);
      if (!pieces.some(s=>signed(s) && uncertain(s)===uncertain(clause) &&
          (!actor || signer(s)===actor) &&
          (!/install/i.test(clause) || /install/i.test(s)) &&
          (!/\b(?:not|never|no)\b/i.test(s) || /\b(?:not|never|no)\b/i.test(clause))))
        return "contract_mismatch";
    }
    for (const hit of clause.matchAll(/\b(?:cyber|commercial auto|business interruption|flood|earthquake|umbrella|inland marine|workers['’]? compensation|professional liability|excess liability|equipment breakdown)\b/gi)) {
      if (!pieces.some(s=>s.toLowerCase().includes(hit[0].toLowerCase()) && uncertain(s)===uncertain(clause)))
        return "coverage_mismatch";
    }
  }
  return "";
}

// Shared deterministic checks. Reject risky assertions before independent review.
// Never combine unrelated passages to support a single assertion.
function grounded(text, passages) {
  const mismatch = materialMismatch(text, passages);
  if (mismatch) return mismatch;
  const norm = (s) =>
    s.toLowerCase().replace(/[’]/g, "'").replace(/\s+/g, " ").trim();
  const parts = (s) =>
    norm(s)
      .split(/(?<!\d)\.|\.(?!\d)|[!?;\n]+|\s+(?:but|however|whereas|while)\s+/)
      .filter(Boolean);
  const negative = (s) =>
    /\b(no|never|without|not|lacks?|unsprinklered|unprotected|absent|pending|awaiting|unanswered|unconfirmed|unverified|unavailable|none)\b|n't\b|\brules? out\b/.test(
      s,
    );
  const pieces = passages.flatMap((p) => parts(p.text));
  const planned = /\b(?:will|might|may|could|should|would|shall|to be|scheduled|intend|plan|proposed|draft|unsent|expected|pending)\b/;
  const uncertain = /\b(?:may|might|could|possibly|perhaps|probably|reported(?:ly)?|believes?|thinks?|appears?|uncertain|unconfirmed|unverified|awaiting)\b/;
  // Never let two unrelated rows supply the identifier and amount separately.
  const identifiers = (s) => s.match(/\b[a-z]{1,10}-\d{2,}\b/g) || [];
  const amounts = (s) => [...s.matchAll(/(?:\$|\busd\s*)\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:million|thousand|[mk])\b)?/g)]
    .map(m => m[0].replace(/usd|[$,\s]/g, ""));
  const balances = (s) => [...s.matchAll(/\b(paid|outstanding|incurred|reserve)\s*(?:amount\s*)?(?:is|of|was|:|=)?\s*((?:usd\s*|\$)\s*\d[\d,]*(?:\.\d+)?)/g)]
    .map(m => m[1]+"="+amounts(m[2])[0]);
  for (const raw of parts(text)) {
    const clause = raw.trim();
    if (!clause) continue;
    // A request to determine an unknown is not an assertion of the answer.
    const inquiry = /^(?:please )?(?:check|verify|confirm|determine|ask|establish) whether\b/.test(clause)
      && !/\b(?:because|since|although|despite|already|given|therefore)\b/.test(clause);
    const literal = pieces.some((s) => s.trim() === clause);
    if (!inquiry) {
      const keys = identifiers(clause);
      const linked = keys.length ? pieces.filter(s =>
        keys.every(key => identifiers(s).includes(key)) && new Set(identifiers(s)).size === 1) : [];
      if (keys.length && balances(clause).some(b => !linked.some(s => balances(s).includes(b)))) return "amount_subject";
      for (const amount of amounts(clause)) {
        if (keys.length && !linked.some(s => amounts(s).includes(amount)))
          return "amount_subject";
      }
    }
    const activity =
      /\b(?:operates?|runs?|manages?|owns?|manufactures?|distributes?|sells?|specializes? in|business (?:is|activity is)|occupancy is|used as)\s+(?:an? |the )?(.+)/.exec(
        clause
          .replace(/\b(period|term|coverage|policy) runs? (?=(?:through|from|until|to)\b)/g, "$1 ")
          .replace(/\bloss runs?\b/g, "loss report"),
      );
    if (activity && !literal && !inquiry) {
      const object = activity[1]
        .split(/,|\s+(?:at|in|with|for|from)\s+/)[0]
        .trim();
      if (
        !object ||
        !pieces.some(
          (s) => s.includes(object) && negative(s) === negative(clause) && (!uncertain.test(s) || uncertain.test(clause)),
        )
      )
        return "unsupported_activity";
    }
    if (!inquiry &&
      /\b(?:has|have|is|are|was|were|lacks?|without|no|equipped|protected|be)\s+(?:(?:fully|not|no|automatic|working|fire|with|by|an|a|any|installed|wet|dry|pipe)\s+){0,6}(?:un)?sprinkler\w*|\bsprinklers? (?:are |is )?(?:present|absent|installed|missing|yes|no)\b/.test(
        clause,
      )
    ) {
      const attribution = /\b(broker|email|message|correspondence)\b/.test(
        clause,
      )
        ? "mail"
        : /\b(document|file|page|application|report|schedule|description|attachment|pdf)\b/.test(
              clause,
            )
          ? "document"
          : "";
      const relevant = !attribution
        ? passages
        : passages.filter((p) =>
            attribution === "mail"
              ? /-email$/.test(p.id)
              : !/-email$/.test(p.id),
          );
      const states = relevant
        .flatMap((p) => parts(p.text))
        .filter((s) => /sprinkler/.test(s));
      if (
        !states.some(
          (s) =>
            negative(s) === negative(clause) &&
            (!uncertain.test(s) || uncertain.test(clause)),
        ) ||
        (!literal && states.some((s) => negative(s) !== negative(clause)))
      )
        return "protection";
    }
    const broker = /\b(?:broker|email|correspondence|message)\b/.test(clause);
    if (
      broker &&
      /\b(?:install\w*|fitting)\b/.test(clause) &&
      /\b(?:rules? out|excludes?|denies|states?|says?|confirms?|offers?|available|provided)\b/.test(
        clause,
      )
    ) {
      const emails = passages
        .filter((p) => /-email$/.test(p.id))
        .flatMap((p) => parts(p.text));
      if (
        !emails.some(
          (s) =>
            /install\w*|fitting/.test(s) && negative(s) === negative(clause),
        )
      )
        return "installation_origin";
    }
    // A draft or an inbound note is never a receipt for an outbound action.
    const delivered =
      /\b(?:replied|responded|emailed|contacted|notified|sent|delivered|forwarded)\b/;
    const direction = (s) =>
      /\b(?:the )?broker (?:has |had |already )?(?:replied|responded|emailed|sent|forwarded)\b|\bfrom (?:the )?broker\b/.test(s) ? "incoming" :
      /\b(?:to (?:the )?broker|broker (?:was |has been )?(?:notified|contacted))\b/.test(s) ? "outgoing" : "";
    if (
      delivered.test(clause.replace(/\b(?:will|may|might|would|shall|should|could) (?:soon )?be (?:sent|delivered|forwarded|notified|contacted|emailed)\b/g, "")) &&
      !/\b(?:please|whether|if|verify|check)\b/.test(clause)
    ) {
      const records = passages
        .filter((p) => /^(?:work$|event-|delivery-)/.test(p.id))
        .flatMap((p) => parts(p.text));
      if (
        !records.some(
          (s) =>
            delivered.test(s) &&
            negative(s) === negative(clause) &&
            !planned.test(s) &&
            (!direction(clause) || direction(s) === direction(clause)),
        )
      )
        return "delivery_record";
    }
  }
  return "";
}

// Request locators are local to the original message. Only complete, short
// passages are addressable. Never splice a later amendment into the quote.
function requestPassages(text) {
  const choices = {};
  for (const line of text.split(/\r?\n/)) {
    const clean = line.trim().replace(/\s+/g, " ");
    for (const part of clean.length <= 260 ? [clean] : clean.split(/(?<=[.?!])\s+/)) {
      if (part.length >= 8 && part.length <= 260)
        choices["@" + (Object.keys(choices).length + 1)] = part;
    }
  }
  return choices;
}
