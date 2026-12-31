"""Conservative presentation hints for the supported layouts. Never an approval or review."""

import re

from .packet import dossier
from .rules import GUIDE


def sender(message):
    parts = message["body"].strip().rsplit("\n", 2)
    if len(parts) == 3 and " | " in parts[-1]:
        return parts[1].strip(), parts[-1].split(" | ")[0].strip()
    return message["sender"], "Broker"


def deadline(body):
    stamp = re.search(r"^Reply requested: ([^\n]{1,45})", body, re.MULTILINE)
    if stamp:
        return stamp[1].strip().removesuffix(" ET")
    if re.search(r"\btoday\b", body, re.IGNORECASE):
        return "Today"
    match = re.search(
        r"\b(monday|tuesday|wednesday|thursday|friday|this week)\b", body, re.IGNORECASE
    )
    if not match:
        return ""
    if "week" in match[0].lower():
        return "This week"
    time = re.search(
        r"\b(noon|morning|\d{1,2}(?::\d\d)? ?(?:am|pm))\b", body, re.IGNORECASE
    )
    return match[0][:3].title() + (
        ", " + time[0].upper()
        if time and time[0][0].isdigit()
        else " " + time[0]
        if time
        else ""
    )


def hints(snap):
    messages = snap["messages"]
    first = messages[0]
    d = dossier(messages)
    doc = next(f for f in first["files"] if "r1-a" + str(f["ordinal"]) == d["form"])
    text = " ".join(doc["evidence"]["pages"]["1"].lower().split())
    mail = first["body"].lower()
    schedules = list(d["schedules"].values())
    rows = schedules[-1] if schedules else []
    actual = {r["address"].rsplit(", ", 1)[-1][:-3] for r in rows}
    missing = sorted(set(d["cities"]) - actual)
    reports = list(d["reports"].values())
    status = reports[-1]["status"] if reports else None
    broken = [(m["revision"], f) for m in messages for f in m["files"] if f["problem"]]
    scanned = (
        any((f["evidence"] or {}).get("manual_pages") for f in first["files"])
        and len(reports) < 2
    )
    incomplete = any(not r["construction"] or not r["sprinklered"] for r in rows)
    workshop = bool(
        re.search(r"\b(?:manufacture|manufacturing|workshop|workroom)\b", text)
    )
    industry = (
        "restaurant_equipment_distribution"
        if "restaurant equipment" in text
        else "manufacturing"
        if workshop
        and (
            "distributor" not in text
            or re.search(r"\b(?:we|staff|employees) manufacture\b", text)
        )
        else "office_furniture_distribution"
        if "office furniture" in text
        else "unknown"
    )
    customer = bool(
        re.search(
            r"customers? (?:contract|hire|sign|make their own)", text + " " + mail
        )
    )
    broker_hires = any(
        re.search(
            r"\bhires? (?:an? |the )?(?:outside |independent )?installer", sentence
        )
        and not re.search(r"\b(?:not|never|may|might|maybe|if|whether)\b|\?", sentence)
        and not re.search(r"\bcustomers? hires?\b", sentence)
        for sentence in re.split(r"(?<=[.!?])\s+", mail)
    )
    conflict = (
        broker_hires
        and customer
        or (
            "installation is available" in mail and "installation or service no" in text
        )
    )
    if conflict:
        install = "unknown"
    elif customer:
        install = "customer"
    elif "we subcontract" in text:
        install = "subcontract"
    elif "no installation" in text:
        install = "none"
    else:
        install = "unknown"
    for m in messages[1:]:
        parties = {installer_party(s) for s in re.split(r"(?<=[.!?])\s+", m["body"])}
        parties.discard(None)
        if parties:
            install = parties.pop() if len(parties) == 1 else "unknown"
    elevated = any(v > GUIDE["gl_limit"][k] for k, v in d["limits"].items())
    topics = []
    if not rows or missing:
        topics.append("schedule")
    if conflict:
        topics.append("installer")
    if (
        status != "period_covered"
        or scanned
        or set(reports[-1]["lines"]) != {"property", "gl"}
    ):
        topics.append("history")
    if incomplete or workshop:
        topics.append("building")
    if install == "unknown" and not conflict:
        topics.append("installer")
    interest = bool(re.search(r"\b(?:consider|interest|indication|fit|steer)\b", mail))
    request = (
        "interest"
        if interest
        else "terms"
        if re.search(r"\b(?:terms|quote)\b", mail)
        else "review"
    )
    mixed = bool(
        re.search(r"property terms", mail)
        and re.search(r"interest in (?:gl|liability)", mail)
    )
    if missing:
        task = "Check missing location"
    elif broken:
        task = "Replace damaged report"
    elif scanned:
        task = "Inspect unreadable page"
    elif conflict:
        task = "Resolve installer conflict"
    elif status == "stale_issue":
        task = "Check report date"
    elif not reports:
        task = "Request loss history"
    elif workshop:
        task = "Check workshop use"
    elif install == "subcontract":
        task = "Review subcontracting"
    elif (
        sum((r["building_usd"] or 0) + (r["contents_usd"] or 0) for r in rows)
        > GUIDE["property_limit"]["senior"]
    ):
        task = "Check quote authority"
    elif len(actual) == 2:
        task = "Verify both sites"
    else:
        task = "Verify property values"
    return {
        "glLimit": GUIDE["gl_limit"]["occurrence"],
        "prompt": task,
        "topics": topics,
        "industry": industry,
        "installer": install,
        "conflict": conflict,
        "contractConflict": broker_hires
        and bool(
            re.search(r"\bcustomers? (?:contracts?|signs?|hires?) directly\b", text)
        ),
        "workshop": workshop,
        "scan": scanned,
        "elevated": elevated,
        "missing": missing,
        "sites": len(actual),
        "expected": len(d["cities"]),
        "damaged": broken[0][1]["filename"] if broken else None,
        "history": status,
        "package": request,
        "property": "terms" if mixed else request,
        "gl": "interest" if mixed else request,
        "logo": "Factory"
        if workshop
        else "BriefcaseBusiness"
        if install == "subcontract"
        else "Boxes"
        if not reports
        else "Building2"
        if len(actual) == 2
        else "Warehouse",
    }


# Use the latest explicit instruction. A later withdrawal, condition or
# conflicting instruction requires clarification, not a substring match.
_SCOPE = re.compile(
    r"\b(?:separate(?:ly)?|independently|together|package|combined|split|bundle\w*|"
    r"withdraw\w*|revoke\w*|rescind\w*|disregard|ignore|hold off|do not proceed|one (?:policy|quote)|permission|consent|no longer|cancel\w*|take (?:it|that) back)\b",
    re.IGNORECASE,
)
_ALLOW = re.compile(
    r"(?:(?:your team|you|the carrier) (?:may|can)|please) "
    r"(?:(?:handle|review|consider|quote|process) (?:each line|each coverage|both lines|"
    r"the two lines|the lines|property and (?:general liability|gl)) (?:separately|independently)"
    r"|(?:provide|offer|issue|send) separate (?:terms|quotes|decisions|reviews))"
    r"(?: and let me know by [\w :]+)?[.!]?"
    r"|(?:separate (?:terms|quotes|reviews|decisions)|separate handling) "
    r"(?:is|are) (?:acceptable|permitted|approved|allowed|fine)[.!]?"
    r"|can we get separate (?:terms|quotes)(?: by [\w :]+)?\?",
    re.IGNORECASE,
)


def split_instruction(messages):
    for message in reversed(messages):
        sentences = re.split(r"(?<=[.?!])\s+|[\r\n]+", message["body"].strip())
        relevant = [s.strip() for s in sentences if _SCOPE.search(s)]
        if not relevant:
            continue
        if any(
            not _ALLOW.fullmatch(s) or re.search(r"\bif\b", s, re.IGNORECASE)
            for s in relevant
        ) or re.search(
            r"\b(?:unless|conditional|subject to|provided that|instead|not authorized|do not|only if|on condition)\b|^>|^On .+wrote:",
            message["body"],
            re.IGNORECASE | re.MULTILINE,
        ):
            return None
        return {"email": f"r{message['revision']}-email", "excerpt": relevant[-1]}
    return None


def installer_party(text):
    """Return an evidence hint, never a verified answer or grant."""
    sentence = " ".join(text.casefold().split())
    if re.search(
        r"\b(?:no|not|never|neither|nor|may|could|would|if|might|believes?|thinks?|expects?|assumes?|pending|proposed|plans?|previously|used to|awaiting|unclear|unsure|unconfirmed|possibly|perhaps|cannot)\b|n['’]t\b|\?",
        sentence,
    ):
        return None
    party = r"(applicants?|insured|customers?|clients?|we|policyholders?)"
    contract = (
        r"(?:installation|installer(?:['’]s)?|fitting) (?:contracts?|agreements?)"
    )
    matches = re.findall(
        rf"\b{party} (?:has |have )?(?:(?:signs?|signed|executes?|executed|holds?) (?:the |an? )?{contract}"
        r"|(?:hires?|hired|contracts?|contracted|signs?|signed|subcontracts?) (?:directly )?(?:with )?(?:an? |the )?(?:(?:independent|outside|licensed|trade|local|fitting|installation) ){0,3}(?:installers?|contractors?)"
        r"|(?:contracts?|hires?|signs?) directly (?:with )?(?:an? |the )?installation company)\b",
        sentence,
    )
    matches += re.findall(
        rf"\b{contract} (?:is |was |has been )?(?:signed|executed|held) by (?:the )?{party}\b",
        sentence,
    )
    parties = {
        "customer" if p.startswith(("customer", "client")) else "subcontract"
        for p in matches
    }
    if re.search(
        r"\b(?:applicant|insured|we) performs? (?:the )?installation\b", sentence
    ):
        parties.add("applicant")
    return parties.pop() if len(parties) == 1 else None


def candidates(snap, questions, *, excerpts=None):
    """Match later documents to open topics. A candidate still needs human verification."""
    result = {k: {} for k in questions}
    for message in snap["messages"][1:]:
        revision = message["revision"]
        prefix = f"r{revision}"
        body = message["body"]

        def offer(topic, source, title, excerpt="", revision=revision):
            if topic in questions and questions[topic]["asked"] < revision:
                result[topic][source] = f"{title} · revision {revision}"
                if excerpt and excerpts is not None:
                    portions = excerpts.setdefault(topic, {}).setdefault(source, [])
                    if excerpt not in portions:
                        portions.append(excerpt)

        def narrative(text, source):
            for excerpt in re.split(r"(?<=[.!?])\s+", text.strip()):
                sentence = " ".join(excerpt.lower().split())
                if re.search(
                    r"\b(?:might|perhaps|possibly|unclear|unconfirmed|unsure|unknown|think|not sure|cannot confirm|not confirmed|awaiting|waiting for|will confirm)\b|\?",
                    sentence,
                ):
                    continue
                # A candidate is an attributed passage, never an automatic resolution.
                if installer_party(sentence):
                    offer("installer", source, "Installation responsibility", excerpt)
                if re.search(
                    r"\b(?:construction|sprinkler\w*|protection|occupancy|building use)\b",
                    sentence,
                ):
                    offer("building", source, "Building details", excerpt)
                if re.search(
                    r"\b(?:claim|reserve|adjuster|outstanding)\b", sentence
                ) and re.search(
                    r"\b(?:open|closed|paid|outstanding|reserve)\b", sentence
                ):
                    offer("claim_update", source, "Claims update", excerpt)
                if re.search(
                    r"\b(?:limits?|occurrence|aggregate)\b", sentence
                ) and re.search(r"\$[\d,.]+|\d+ (?:million|thousand)", sentence):
                    offer("limits", source, "Liability limits", excerpt)

        narrative(body, prefix + "-email")
        body = body.lower()
        for doc in message["files"]:
            ev = doc["evidence"]
            if doc["problem"] or not ev:
                continue
            key = prefix + "-a" + str(doc["ordinal"])
            if "cells" in ev:
                if re.search(
                    r"\b(?:replace(?:s|ment)?|supersede[sd]?|final schedule|use (?:this|the attached) schedule)\b",
                    body,
                ) and not re.search(
                    r"\b(?:may|might|do not|unsure|unconfirmed|tentative|think)\b[^.]{0,45}(?:replace|final|supersede)",
                    body,
                ):
                    offer("schedule", key, doc["filename"])
                offer("building", key, "Schedule details")
            for n, page in ev.get("pages", {}).items():
                page_key = key + "-p" + str(n)
                if "Experience report" in page or "Loss history by coverage" in page:
                    offer("history", page_key, doc["filename"] + " · page " + str(n))
                narrative(page, page_key)
    return result


def replacement(snap):
    """Match a single broken file or image-only page with a later readable report."""
    messages = snap["messages"]
    old = [
        (m["revision"], f, part)
        for m in messages[:-1]
        for f in m["files"]
        for part in (
            ["file"] if f["problem"] else f["evidence"].get("manual_pages", [])
        )
    ]
    new = messages[-1]
    if len(old) != 1 or not re.search(
        r"in place of|replac", new["body"], re.IGNORECASE
    ):
        return None
    rev, source, part = old[0]
    reports = dossier(messages)["reports"]
    candidates = [
        f
        for f in new["files"]
        if f["filename"] == source["filename"]
        and not f["problem"]
        and not f["evidence"].get("manual_pages")
        and set(reports.get(f"r{new['revision']}-a{f['ordinal']}", {}).get("lines", []))
        == {"property", "gl"}
    ]
    if len(candidates) != 1:
        return None
    return (rev, source["ordinal"], part), (new["revision"], candidates[0]["ordinal"])
