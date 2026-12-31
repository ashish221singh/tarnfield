"""Render the same controlled rule text used in the application."""

import json
from datetime import date
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

CONFIG = Path(__file__).resolve().parents[1] / "config"
ink, green, grey, stroke = "#153344", "#006459", "#405565", "#C9D7D9"


def draw(version):
    guide = json.loads((CONFIG / f"guide-{version}.json").read_text())
    quarter = guide["status"].split(", ")[-1]
    start, end = map(date.fromisoformat, guide["effective"])
    period = f"{start.day} {start:%B} - {end.day} {end:%B %Y}"
    doc = Canvas(
        str(CONFIG / f"Tarnfield-guide-{version}.pdf"),
        pagesize=(612, 792),
        invariant=True,
    )
    doc.setTitle(f"Tarnfield Commercial Insurance | New business guide | {quarter}")
    doc.setAuthor("Tarnfield | Synthetic exercise")

    def text(y, value, x=44, font="Helvetica", sz=11, col=ink):
        assert x + doc.stringWidth(value, font, sz) <= 572 and y >= 25, (y, value)
        doc.setFillColor(HexColor(col))
        doc.setFont(font, sz)
        doc.drawString(x, y, value)

    def line(y):
        doc.setStrokeColor(HexColor(stroke))
        doc.line(44, y, 568, y)

    def page(num, title, label, desc):
        text(
            750,
            "TARNFIELD     /     COMMERCIAL INSURANCE",
            font="Helvetica-Bold",
            sz=9,
            col=green,
        )
        text(750, f"NEW BUSINESS     /     {quarter}", 432, sz=9, col=grey)
        line(733)
        text(684, title, font="Times-Bold", sz=29)
        text(654, label, font="Helvetica-Bold", sz=12, col=green)
        for i, row in enumerate(simpleSplit(desc, "Helvetica", 11.5, 516)):
            text(631 - 16 * i, row, sz=11.5, col=grey)
        line(57)
        text(
            34,
            f"Fictional exercise     /     Guide {version}     /     {period}",
            sz=9,
            col=grey,
        )
        text(34, f"0{num} / 03", 531, sz=9, col=green)

    used = []

    def block(y, key, title):
        used.append(key)
        line(y)
        text(y - 22, key, font="Helvetica-Bold", sz=11, col=green)
        text(y - 22, title, 95, "Helvetica-Bold", 12)
        y -= 37
        for row in simpleSplit(guide["rules"][key], "Helvetica", 10.5, 467):
            text(y, row, 95, sz=10.5, col=grey)
            y -= 14
        return y - 5

    def note(y, heading, body):
        assert y >= 160, y
        doc.setFillColor(HexColor("#EAF4F0"))
        doc.roundRect(44, y - 85, 524, 85, 8, stroke=0, fill=1)
        text(y - 22, heading, 58, "Helvetica-Bold", 11, green)
        for i, s in enumerate(simpleSplit(body, "Helvetica", 10.5, 491)):
            assert i < 3
            text(y - 41 - 15 * i, s, 58, sz=10.5)

    page(
        1,
        "Who can review the risk?",
        "Client requirements",
        "Use this guide for new commercial property and general liability submissions. The following three requirements come from Underwriting Operations. Pages 2 and 3 describe the demo assumptions.",
    )
    y = 578
    for key, label in [
        ("A1", "Quote authority by total insured value (TIV)"),
        ("A2", "Mandatory referrals"),
        ("C1", "Claims history"),
    ]:
        y = block(y, key, label)
    text(y - 34, "Read the file in three steps", font="Times-Bold", sz=19)
    for i, s in enumerate(
        [
            "Identify the requested coverages, locations, activities and any gaps in the evidence.",
            "Check every applicable appetite rule, even if the account is within the amount limit.",
            "Show the sources and open questions to the person responsible for the next action.",
        ]
    ):
        text(
            y - 66 - i * 27,
            str(i + 1).zfill(2),
            font="Helvetica-Bold",
            sz=10,
            col=green,
        )
        text(y - 66 - i * 27, s, 75, sz=11)
    note(
        177,
        "Human decisions only",
        "A referral flag leaves the action open. A named person decides whether to quote, decline or refer, and records why. A request for missing information is a separate broker communication.",
    )
    doc.showPage()
    page(
        2,
        "What needs referral?",
        "Demo assumptions    /    Distribution program",
        "Apply S1 and S2 across both coverages. Apply P1 and P2 to each requested building and G1 and G2 to general liability. Keep all applicable findings, even when another check is unresolved.",
    )
    y = 584
    for key, label in [
        ("S1", "Risk location"),
        ("S2", "Primary business"),
        ("P1", "Building use"),
        ("P2", "Construction and sprinkler protection"),
        ("G1", "Responsibility for installation"),
        ("G2", "Liability limits"),
    ]:
        y = block(y, key, label)
    note(
        y,
        "Missing facts and conflicting evidence",
        "Keep both sources visible. Confirm who holds a contract or which locations are included before treating an ambiguous statement as a confirmed exception.",
    )
    doc.showPage()
    page(
        3,
        "How to prepare the file",
        "Demo assumptions    /    Evidence and controls",
        "Keep the original broker request open until a person answers it. For submissions complete on arrival, aim to respond that day. Track any request for missing information separately.",
    )
    y = 596
    for key, label in [
        ("D1", "Report dates and coverage"),
        ("D2", "Locations and values"),
        ("F1", "Unreadable evidence and open claims"),
        ("B1", "Package or separate coverages"),
        ("R1", "Who receives the referral?"),
        ("H1", "Decision record"),
        ("V1", "Quarterly updates"),
    ]:
        y = block(y, key, label)
    assert y >= 55, y
    assert set(used) == set(guide["rules"])
    doc.showPage()
    doc.save()


if __name__ == "__main__":
    for version in ("v4", "v5"):
        draw(version)
