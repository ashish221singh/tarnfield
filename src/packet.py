"""Bounded layout adapters for synthetic documents. No identity shortcuts or case answer keys."""

import re
from datetime import datetime
from decimal import Decimal

from .evidence import table
from .rules import GUIDE, appetite, authority, effective, loss_history, reconcile


def date_of(text):
    for fmt in ("%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%Y-%m-%d", "%d %B %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ValueError("Review report dates")


def report_dates(text, received):
    def extract(pattern):
        m = re.findall(pattern, text, re.MULTILINE)
        return date_of(m[0]) if len(m) == 1 else None

    issued = extract(r"^(?:Issue date|Issued) (.+)$")
    valued = extract(r"(?:^Valuation date | /   Valued )(.+)$")
    dates = re.findall(
        r"^(?:Coverage period )?([^\n]+) through ([^\n]+)$", text, re.MULTILINE
    )
    periods = [(date_of(a), date_of(b)) for a, b in dates]
    return {
        "issued": str(issued) if issued else None,
        "valued": str(valued) if valued else None,
        "periods": [[str(a), str(b)] for a, b in periods],
        "status": loss_history(received, issued, valued, periods),
    }


def pdf_sites(text):
    pattern = (
        r"^(.+, [^,\n]+ [A-Z]{2}) (Warehouse|Workshop|Distribution center|Depot)\n"
        r"Building \$([0-9]{1,3}(?:,[0-9]{3})*)\nContents including stock \$([0-9]{1,3}(?:,[0-9]{3})*)"
        r"(?:\nConstruction and protection (.+) / (Sprinklered|Unsprinklered))?$"
    )
    rows = []
    for i, (address, use, b, k, kind, sprinkler) in enumerate(
        re.findall(pattern, text, re.MULTILINE), 1
    ):
        rows.append(
            {
                "site": str(i),
                "building": "1",
                "address": address,
                "source": f"p2-{i}",
                "label": use,
                "construction": kind or None,
                "sprinklered": {"Sprinklered": "Yes", "Unsprinklered": "No"}.get(
                    sprinkler
                ),
                "building_usd": int(b.replace(",", "")),
                "contents_usd": int(k.replace(",", "")),
            }
        )
    if (
        not rows
        or len(rows) != text.count("Building $")
        or len(rows) != text.count("Contents including stock $")
    ):
        raise ValueError("Reconcile PDF inventory")
    return rows


def liability_limits(text):
    """Accept only individually labelled USD limits with explicit scale."""
    amount = r"\$((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)(M?)"
    limits = {}
    for key, pattern in [
        ("occurrence", amount + r" each occurrence\b"),
        ("general_aggregate", amount + r" general(?: aggregate)?(?=\s*(?:/|$))"),
        (
            "products_completed",
            r"(?:Products & completed work "
            + amount
            + r"(?=\s|$)|"
            + amount
            + r" products and completed work\b)",
        ),
    ]:
        matches = list(re.finditer(pattern, text, re.MULTILINE | re.IGNORECASE))
        if len(matches) != 1:
            continue
        groups = matches[0].groups()
        value, scale = groups[:2] if groups[0] else groups[2:]
        usd = Decimal(value.replace(",", "")) * (1_000_000 if scale else 1)
        if usd == int(usd) and 0 < usd <= 2**53 - 1:
            limits[key] = int(usd)
    return limits


def dossier(packet):
    """Index candidate exhibits and retain version provenance before applying policy."""
    schedules, reports, forms, unsupported = {}, {}, [], []
    for m in packet:
        for doc in m["files"]:
            src = f"r{m['revision']}-a{doc['ordinal']}"
            ev = doc["evidence"]
            if not ev:
                continue
            if "cells" in ev:
                schedules[src] = table(ev)
                continue
            pages = ev["pages"]
            text = pages.get("1", "")
            if "Commercial application" in text or "New business request" in text:
                forms.append((src, text))
                if "Schedule of values" in pages.get("2", ""):
                    schedules[src] = pdf_sites(pages["2"])
            elif "Loss history by coverage" in text or "Experience report" in text:
                received = datetime.fromisoformat(m["received"]).date()
                reports[src] = report_dates(text, received)
                reports[src]["lines"] = [
                    k
                    for k, marker in [
                        ("property", "PROPERTY"),
                        ("gl", "GENERAL LIABILITY"),
                    ]
                    if re.search(
                        r"^(?:\d+\s+)?" + marker + r"(?: *$| +/)",
                        text.upper(),
                        re.MULTILINE,
                    )
                ]
            else:
                unsupported.append(src)
    if len(forms) != 1:
        raise ValueError("Confirm active application")
    form, text = forms[0]
    count = re.search(
        r"(?:Owned warehouse sites|Insured locations|Covered sites) (\d+) in [A-Za-z .-]+ / (.+?) Storage ",
        " ".join(text.split()),
        re.IGNORECASE,
    )
    cities = count[2].split(", ") if count else []
    if (not count and form not in schedules) or (
        count and len(set(cities)) != int(count[1])
    ):
        raise ValueError("Check requested locations")
    limits = liability_limits(text)
    if set(limits) != set(GUIDE["gl_limit"]):
        unsupported.append(form + "-p1")
    for key, rows in schedules.items():
        for row in rows:
            row["source"] = key + "-" + row["source"]
    return {
        "form": form,
        "cities": cities,
        "schedules": schedules,
        "reports": reports,
        "limits": limits,
        "unsupported": unsupported,
    }


def evaluate(packet, review, day, *, guide=GUIDE):
    """Review is trusted local human input, never a model response."""
    d = dossier(packet)

    def select(container, key):
        if key in review:
            return review[key] if review[key] in container else None
        if len(container) == 1:
            return next(iter(container))
        return None

    schedule = select(d["schedules"], "schedule")
    report = select(d["reports"], "report")
    rows = d["schedules"].get(schedule, [])
    uses = dict(review.get("uses", {}))
    for row in rows:
        if row.get("label") == "Workshop":
            uses[row["source"]] = "workshop"
    issues = appetite(
        rows, review.get("industry"), uses, review.get("installer"), d["limits"]
    )
    for item in issues:
        if item["source"] == "application":
            item["source"] = d["form"] + "-p1"
        elif item["source"] == "installation":
            item["source"] = d["form"] + "-p1 + correspondence"

    def gap(key, scope, src, reason):
        issues.append(
            {
                "rule": key,
                "scope": scope,
                "source": src,
                "reason": reason,
                "kind": "verify",
            }
        )

    if day < datetime.fromisoformat(packet[-1]["received"]).date():
        raise ValueError("Review cannot precede the evidence")
    if not effective(day, guide):
        gap("V1", "both", "guide", "No effective guide")
    for src in d["unsupported"]:
        gap("F1", "both", src, "Review unsupported exhibit")
    if review.get("identity_verified") is not True:
        gap("H1", "both", d["form"], "Confirm applicant, scope and term")
    if not rows:
        gap("D2", "both", "schedule", "Confirm active schedule and risk locations")
    total = None
    complete = False
    if rows:
        addresses = sorted({row["address"] for row in rows})
        inventory = reconcile(rows, addresses)
        total = inventory["known_usd"]
        wanted = set(d["cities"])
        actual = {addr.split(", ")[-1][:-3] for addr in addresses}
        if wanted and wanted != actual:
            gap(
                "D2",
                "both",
                schedule,
                "Reconcile requested locations " + ", ".join(sorted(wanted ^ actual)),
            )
        expected = review.get("inventory")
        keys = [(r["address"], r["building"]) for r in rows]
        if not expected or sorted(map(tuple, expected)) != sorted(keys):
            gap(
                "D2",
                "property",
                schedule,
                "Confirm all requested buildings against the active schedule",
            )
        elif inventory["complete"] and (not wanted or wanted == actual) and total > 0:
            complete = True
        if not inventory["complete"] or total <= 0:
            gap("D2", "property", schedule, "Check insured values")
        if review.get("values_verified") is not True:
            gap("D2", "property", schedule, "Check subtotal against active source rows")
            complete = False
    for line in ("property", "gl"):
        loss = d["reports"].get(report, {})
        if not loss:
            gap(
                "C1",
                line,
                "history",
                "Confirm active loss report"
                if d["reports"]
                else "Obtain readable loss history",
            )
        elif line not in loss["lines"] or loss["status"] != "period_covered":
            reason = loss["status"] if line in loss["lines"] else "missing coverage"
            gap("D1", line, report, reason)
        if review.get(line + "_loss_review") is not True:
            gap(
                "F1",
                line,
                report or "history",
                "Verify claims and review any open losses",
            )
    return {
        "guide": guide["version"],
        "current": effective(day, guide),
        "scope": review.get("scope"),
        "split_authorized": review.get("split_authorized") is True,
        "schedule": schedule,
        "report": report,
        "known_usd": str(total) if total is not None else None,
        "complete_inventory": complete,
        "authority": authority(
            total if review.get("values_verified") is True else None, complete
        ),
        "issues": issues,
        "exhibits": d,
    }
