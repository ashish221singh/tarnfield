"""Additional fictional broker correspondence. No expected answers in the inbox."""

from datetime import datetime
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1] / "samples-v4"
TERM = "February 1, 2027 through February 1, 2028"
CASES = [
    (
        "ME-110",
        "Lakeview Workplace LLC",
        "11:10",
        (
            "Can we get separate terms? They keep upholstered seating at the warehouse. "
            "A third party handles fitting if needed. Loss runs attached. I don't recall any losses this year."
        ),
        (
            "Ohio distributor of finished office furniture. Stores upholstered chairs in cartons. "
            "No fabrication, assembly or upholstery work at the warehouse."
        ),
        "Installation by others when requested.",
        "$1M each occurrence / $2M general / $2M products and completed work",
        [("18 Larch Way, Kent OH", "Warehouse", 12_000_000, 8_000_000)],
    ),
    (
        "ME-112",
        "Farrow Kitchen Equipment Inc",
        "11:43",
        (
            "Please keep both lines together. The $2M is what the landlord wants. "
            "Our client thinks the claim was closed but I've asked the carrier for an update."
        ),
        (
            "Wholesale restaurant equipment distributor in Indiana. Appliances stored in their "
            "original cartons. Field connections made by a local trade contractor."
        ),
        "We arrange it. The restaurant usually pays them directly.",
        "$2M each occurrence / $4M general / $4M products and completed work",
        [("51 Clover Lane, Muncie IN", "Distribution center", 4_400_000, 2_000_000)],
    ),
    (
        "ME-115",
        "Oriole Office Interiors Ltd",
        "12:15",
        (
            "Looking for a steer on the two sites. They stopped making chairs at the depot. "
            "If the workshop is a problem, could you still look at the rest? No changes to the location list yet."
        ),
        (
            "Ohio office furniture distributor. At the Newark workshop staff manufacture upholstered "
            "chairs on site. The Zanesville depot stores finished stock only."
        ),
        "Customers hire installers directly. No subcontracting.",
        "$1M each occurrence / $2M general / $2M products and completed work",
        [
            ("22 Grove St, Newark OH", "Workshop", 4_500_000, 800_000),
            ("17 Park St, Zanesville OH", "Depot", 11_000_000, 3_720_000),
        ],
    ),
]


def send(path, sender, subject, mid, clock, note, files, parent=None):
    mail = EmailMessage(policy=SMTP)
    mail["From"] = sender
    mail["To"] = "newbusiness@tarnfield.example"
    mail["Date"] = datetime.fromisoformat(f"2026-12-14T{clock}:00-05:00")
    mail["Subject"] = subject
    mail["Message-ID"] = f"<{mid}>"
    if parent:
        mail["In-Reply-To"] = f"<{parent}>"
    mail.set_content(note)
    for file in files:
        subtype = (
            "pdf"
            if file.suffix == ".pdf"
            else "vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        mail.add_attachment(
            file.read_bytes(),
            maintype="application",
            subtype=subtype,
            filename=file.name,
        )
    mail.set_boundary("broker-" + path.parent.name + "-" + path.stem)
    path.write_bytes(mail.as_bytes())


def sheet(c, ref, name, title, page):
    c.setFillColor(HexColor("#193248"))
    c.rect(0, 692, 612, 100, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(42, 758, "MILL END    /    COMMERCIAL PLACEMENTS")
    c.drawRightString(570, 758, ref)
    c.setFont("Times-Bold", 24)
    c.drawString(42, 718, title)
    c.setFillColor(HexColor("#193248"))
    c.setFont("Helvetica-Bold", 15)
    c.drawString(42, 650, name)
    c.setFont("Helvetica", 11)
    c.drawString(42, 629, TERM)
    c.setFont("Helvetica", 9)
    c.drawString(42, 40, "Synthetic application   /   All figures USD")
    c.drawRightString(570, 40, f"{page} of 2")


def application(path, ref, name, ops, installation, limits, sites):
    c = Canvas(str(path), pagesize=(612, 792), invariant=True)
    c.setTitle(name + " / Coverage request")
    sheet(c, ref, name, "New business request", 1)
    y = 575
    for title, value in [
        ("Business activity", ops),
        ("Installation and subcontractors", installation),
        ("General liability   /   occurrence form", limits),
        (
            "Property   /   owned buildings",
            "Replacement cost requested. Include contents and stock at the locations on the next page.",
        ),
    ]:
        c.setFont("Helvetica-Bold", 11)
        c.drawString(42, y, title)
        c.setFont("Times-Roman", 13)
        for line in simpleSplit(value, "Times-Roman", 13, 515):
            y -= 20
            c.drawString(42, y, line)
        y -= 46
    c.showPage()
    sheet(c, ref, name, "Schedule of values", 2)
    y = 560
    for address, use, building, contents in sites:
        c.setFillColor(HexColor("#E7EFF5"))
        c.rect(42, y - 10, 528, 31, fill=1, stroke=0)
        c.setFillColor(HexColor("#193248"))
        c.setFont("Helvetica-Bold", 11)
        c.drawString(53, y, address)
        c.drawRightString(557, y, use)
        c.setFont("Helvetica", 11)
        for item, value in [
            ("Building", building),
            ("Contents including stock", contents),
        ]:
            y -= 33
            c.drawString(53, y, item)
            c.drawRightString(557, y, f"${value:,}")
        if ref != "ME-110":
            y -= 30
            c.drawString(53, y, "Construction and protection")
            c.drawRightString(557, y, "Masonry / Sprinklered")
        y -= 55
    c.save()


def history(path, ref, name, *, resend=False):
    if ref == "ME-112" and not resend:
        # Deliberate interrupted transfer. Keep the bytes exactly as received.
        path.write_bytes(
            b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n"
        )
        return
    c = Canvas(str(path), pagesize=(612, 792), invariant=True)
    c.setTitle(name + " / Loss detail")
    c.setFillColor(HexColor("#314D47"))
    c.setFont("Times-Bold", 23)
    c.drawString(44, 723, "Alder Mutual   /   Experience report")
    c.setFont("Helvetica", 12)
    lines = [
        name + "   /   " + ref,
        "February 1, 2022 through December 1, 2026"
        if ref == "ME-115"
        else "December 1, 2021 through December 1, 2026",
        "Property   /   No reported claims during this period.",
        "General liability   /   See continuation on page 2."
        if ref == "ME-110"
        else "General liability   /   No reported claims during this period.",
        "Synthetic report   /   USD   /   Valued December 1, 2026",
    ]
    if resend:
        lines[3:4] = [
            "General liability   /   GL-772, slip and fall, March 14, 2026. Open.",
            "Gross paid $5,000. Outstanding $15,000. Incurred $20,000.",
            "Expenses excluded. No other GL claims reported.",
        ]
    lines.append("Issued December 9, 2026")
    for i, line in enumerate(lines):
        c.drawString(44, 670 - 40 * i, line)
    if ref == "ME-110":
        c.showPage()
        # A valid, human-readable image page with no text layer.
        scan = Image.new("L", (1100, 650), 246)
        pen = ImageDraw.Draw(scan)
        for i, line in enumerate(
            [
                "ALDER MUTUAL    /    GENERAL LIABILITY    /    2 OF 2",
                name + "    " + ref,
                "Valued Dec 1, 2026    |    Dec 1, 2021 to Dec 1, 2026",
                "GL-448    Loading dock injury    06 Nov 2026    OPEN",
                "Paid USD 2,500     Outstanding USD 7,500",
                "Gross incurred USD 10,000    Expenses excluded",
                "No other GL claims reported.    Synthetic report",
            ]
        ):
            pen.text(
                (34, 40 + 80 * i), line, fill=24, font=ImageFont.load_default(size=30)
            )
        c.drawImage(ImageReader(scan), 30, 409, width=550, height=325)
    c.save()


def generate():
    for ref, name, clock, note, ops, installation, limits, sites in CASES:
        folder = ROOT / ref
        folder.mkdir(exist_ok=True)
        form, report = folder / "request.pdf", folder / "experience.pdf"
        application(form, ref, name, ops, installation, limits, sites)
        history(report, ref, name)
        send(
            folder / "broker.eml",
            "Kim Park <kim@millend.example>",
            f"{ref} | {name} | Property + GL",
            ref.lower() + "@millend.example",
            clock,
            note + "\n\nKim Park\nMill End | Synthetic exercise",
            [form, report],
        )
        if ref == "ME-112":
            new = folder / "replies" / "experience.pdf"
            new.parent.mkdir(exist_ok=True)
            history(new, ref, name, resend=True)
            send(
                new.with_name("resend.eml"),
                "Kim Park <kim@millend.example>",
                f"Re: {ref} | {name} | Property + GL",
                "me-112-resend@millend.example",
                "16:05",
                "Please use this copy in place of the damaged report. The adjuster hasn't confirmed closure.\n\nKim Park\nMill End | Synthetic exercise",
                [new],
                "me-112@millend.example",
            )
    replies = ROOT / "RWB-841" / "replies"
    send(
        replies / "unclear.eml",
        "Lee Chen <lee@ridgeway.example>",
        "Re: RWB-841 | Elmstead Office Furnishings LLC | Property + GL",
        "rwb-841-4@ridgeway.example",
        "14:35",
        "I've attached what accounts sent for Canton. I think the rest is unchanged but I'll check which list is final. "
        "They use a third party for fitting, same as last year. Can you take a look in the meantime?\n\nLee Chen\nRidgeway Brokerage | Synthetic exercise",
        [replies / "values.xlsx"],
        "rwb-841-0@ridgeway.example",
    )


if __name__ == "__main__":
    generate()
