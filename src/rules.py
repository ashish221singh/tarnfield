"""Deterministic screening of supplied facts. No model or human dispositions."""

import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
GUIDES = {
    v: json.loads((ROOT / f"config/guide-{v}.json").read_text()) for v in ("v4", "v5")
}
# V5 renews the same fictional terms. The shared rule evaluator is safe
# only while every non-calendar provision is identical.
GUIDE = GUIDES["v4"]
for version, policy in GUIDES.items():
    if policy["version"] != version or dict(
        policy, version="", status="", effective=[]
    ) != dict(GUIDE, version="", status="", effective=[]):
        raise ValueError(
            "Register a version-specific evaluator before changing guide terms"
        )

STAFF = json.loads((ROOT / "config/staff.json").read_text())


def money(value):
    """Exact, nonnegative USD. Missing, formula or invalid never maps to zero."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise TypeError("Expected a numeric USD amount")
    d = Decimal(str(value))
    if not d.is_finite() or d < 0 or d.as_tuple().exponent < -2 or d >= 10**15:
        raise ValueError("Invalid USD amount")
    return d


def reconcile(buildings, expected_sites):
    """IDs here are matched address keys. Source rows retain their own IDs too."""
    if (
        not buildings
        or not expected_sites
        or len(set(expected_sites)) != len(expected_sites)
    ):
        raise ValueError("Verify site inventory")
    known = Decimal(0)
    seen, addresses, missing = set(), {}, []
    for b in buildings:
        key = b["site"], b["building"]
        address = b["address"]
        if not all((*key, address)) or key in seen:
            raise ValueError("Missing or duplicate identity")
        if addresses.setdefault(key[0], address) != address:
            raise ValueError("Conflicting site addresses")
        seen.add(key)
        for field in ("building_usd", "contents_usd"):
            if b[field] is None:
                missing.append(b["source"] + " " + field)
            else:
                known += money(b[field])
    if len(set(addresses.values())) != len(addresses):
        raise ValueError("One address appears under multiple site IDs")
    unexpected = set(addresses.values()) - set(expected_sites)
    if unexpected:
        raise ValueError("Verify changed location scope")
    gaps = sorted(set(expected_sites) - set(addresses.values()))
    return {
        "known_usd": known,
        "sites": len(addresses),
        "buildings": len(seen),
        "missing_sites": gaps,
        "missing_values": missing,
        "complete": not gaps and not missing,
    }


def property_check(role, subtotal, *, complete, verified):
    limit = GUIDE["property_limit"].get(role)
    if limit is None:
        return "no_grant"
    if verified is not True or subtotal is None or money(subtotal) == 0:
        return "unresolved"
    if money(subtotal) > limit:
        return "exceeds"
    return "within_amount" if complete is True else "unresolved"


def claim_check(paid, outstanding, incurred):
    if any(n is None for n in (paid, outstanding, incurred)):
        return "unknown"
    return (
        "reconciled"
        if money(paid) + money(outstanding) == money(incurred)
        else "check_basis"
    )


def effective(day, guide=GUIDE):
    first, last = map(date.fromisoformat, guide["effective"])
    return first <= day <= last


def at_receipt(received):
    day = received.astimezone(ZoneInfo("America/New_York")).date()
    matches = [policy for policy in GUIDES.values() if effective(day, policy)]
    if len(matches) > 1:
        raise ValueError("Overlapping guide dates")
    return matches[0] if matches else None


def loss_history(received, issued, valued, intervals):
    """One report, one coverage. Closed calendar intervals can overlap or be adjacent."""
    if not received or not issued or not valued or not intervals:
        return "unknown"
    if any(not a or not b for a, b in intervals):
        return "unknown"
    if not valued <= issued <= received or any(
        a > b or b > valued for a, b in intervals
    ):
        return "invalid_dates"
    rule = GUIDE["loss_history"]
    if (received - issued).days > rule["max_issue_days"]:
        return "stale_issue"
    # Inclusive intervals. Dec 2, 2021 through Dec 1, 2026 is five years.
    end = max(b for _, b in intervals)
    if (received - end).days > rule["max_gap_to_receipt_days"]:
        return "review_old_period"
    after = end + timedelta(days=1)
    try:
        cursor = after.replace(year=after.year - rule["years"])
    except ValueError:
        cursor = after.replace(year=after.year - rule["years"], day=28)
    for start, stop in sorted(intervals):
        if start > cursor:
            return "incomplete"
        cursor = max(cursor, stop + timedelta(days=1))
    return "period_covered"


def authority(subtotal, complete):
    if subtotal is None or money(subtotal) == 0:
        return "unresolved"
    if (
        property_check("senior", subtotal, complete=complete, verified=True)
        == "exceeds"
    ):
        return "cuo"
    if (
        property_check("underwriter", subtotal, complete=complete, verified=True)
        == "exceeds"
    ):
        return "senior" if complete else "at_least_senior"
    return "underwriter" if complete else "unresolved"


def appetite(buildings, industry, uses, installer, limits):
    """Scope each finding. Enumerate the source rows independently of human/agent labels."""
    issues = []

    def add(key, scope, source, reason, refer=False):
        issues.append(
            {
                "rule": key,
                "scope": scope,
                "source": source,
                "reason": reason,
                "kind": "mandatory_referral" if refer else "verify",
            }
        )

    def check(key, scope, source, label, value, accepted, other):
        if value in accepted:
            return
        if value in other:
            add(key, scope, source, f"{label} outside guide ({value})", True)
        else:
            add(key, scope, source, "Confirm " + label)

    check(
        "S2",
        "both",
        "application",
        "primary business",
        industry,
        GUIDE["industries"],
        ("other_confirmed", "manufacturing"),
    )
    for row in buildings:
        source = row["source"]
        state = row["address"].split()[-1]
        if state not in GUIDE["states"]:
            confirmed = state in [
                "AL",
                "AK",
                "AZ",
                "AR",
                "CA",
                "CO",
                "CT",
                "DE",
                "DC",
                "FL",
                "GA",
                "HI",
                "ID",
                "IL",
                "IA",
                "KS",
                "KY",
                "LA",
                "ME",
                "MD",
                "MA",
                "MI",
                "MN",
                "MS",
                "MO",
                "MT",
                "NE",
                "NV",
                "NH",
                "NJ",
                "NM",
                "NY",
                "NC",
                "ND",
                "OK",
                "OR",
                "PA",
                "RI",
                "SC",
                "SD",
                "TN",
                "TX",
                "UT",
                "VT",
                "VA",
                "WA",
                "WV",
                "WI",
                "WY",
                "OH",
                "IN",
            ]
            add(
                "S1",
                "both",
                source,
                "Other state " + state if confirmed else "Verify risk state",
                confirmed,
            )
        use = uses.get(source)
        check(
            "P1",
            "property",
            source,
            "building use",
            use,
            GUIDE["uses"],
            ("upholstery_manufacturing", "workshop", "other_confirmed"),
        )
        check(
            "P2",
            "property",
            source,
            "construction",
            row.get("construction"),
            GUIDE["construction"],
            ("Frame", "Wood frame", "other_confirmed"),
        )
        check(
            "P2",
            "property",
            source,
            "sprinkler protection",
            row.get("sprinklered"),
            (GUIDE["sprinklered"],),
            ("No",),
        )
    check(
        "G1",
        "gl",
        "installation",
        "installation responsibility",
        installer,
        ("customer", "none"),
        ("applicant", "subcontract"),
    )
    for name, cap in GUIDE["gl_limit"].items():
        value = limits.get(name)
        if value is None or money(value) == 0:
            add("G2", "gl", "application", "Confirm " + name)
        elif money(value) > cap:
            add("G2", "gl", "application", f"{name} exceeds USD {cap:,}", True)
    if set(limits) - set(GUIDE["gl_limit"]):
        add("G2", "gl", "application", "Check unlisted limits")
    return issues


def blockers(role, action, line, screen, *, recipient_role=None, decline_grounds=()):
    """Additional prerequisites for a human. A clean result never executes an action."""
    if action not in {"quote", "decline", "refer"} or action not in GUIDE["grants"].get(
        role, []
    ):
        return ["H1: no disposition grant"]
    if line not in {"gl", "property", "package"}:
        return ["B1: unknown scope"]
    errors = []
    if not screen["current"]:
        errors.append("V1: refresh guide and case")
    if screen["scope"] != ("package" if line == "package" else "independent") or (
        line != "package" and not screen["split_authorized"]
    ):
        errors.append("B1: verify broker scope and carrier permission")
    if action == "refer":
        if any(i["rule"] == "H1" for i in screen["issues"]):
            errors.append("H1: confirm case identity")
        if (
            line != "gl"
            and screen["authority"] in ("unresolved", "at_least_senior")
            and recipient_role != "cuo"
        ):
            errors.append(
                "R1: establish final authority before naming a senior recipient"
            )
        permitted = {"cuo"}
        if role == "underwriter" and (line == "gl" or screen["authority"] != "cuo"):
            permitted.add("senior")
        if recipient_role not in permitted:
            errors.append("R1: name a qualified higher authority")
        return errors
    if action == "decline" and (role != "senior" or not decline_grounds):
        errors.append("R1: separate decline authority and grounds required")
    if line != "gl":
        band = screen["authority"]
        if band == "unresolved" or band == "at_least_senior":
            errors.append("D2: unresolved total insured value")
        if band == "cuo" or (
            role == "underwriter" and band in {"senior", "at_least_senior"}
        ):
            errors.append("A1: exceeds quote authority")
    for item in screen["issues"]:
        if (
            action == "decline"
            and item["kind"] == "mandatory_referral"
            and item["rule"] in ("G1", "G2")
            and item in decline_grounds
        ):
            continue
        if line == "package" or item["scope"] in ("both", line):
            errors.append(f"{item['rule']}: {item['reason']} [{item['source']}]")
    return errors
