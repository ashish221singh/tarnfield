"""Generate original, synthetic, replayable broker exhibits. No answers or agent output."""

import re
from datetime import datetime
from email.message import EmailMessage
from email.policy import SMTP
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1] / "samples-v4"
TERM = "01 Feb 2027 to 01 Feb 2028"
XLSX = "vnd.openxmlformats-officedocument.spreadsheetml.sheet"
OFFICE = "Distribution of finished office furniture to US businesses"
no_install = "No installation by the applicant or subcontractors"
# Broker inputs only. Deliberately vary wording, missing files and column order.
cases = [
    (
        "RWB-841",
        "Elmstead Office Furnishings LLC",
        "Lee Chen",
        "Ridgeway Brokerage",
        "08:30",
        36,
        OFFICE,
        "No",
        "Cartoned office furniture on racks",
        "Could you let me know by Wednesday noon Eastern if you can consider both lines? All five warehouses should be included. Installation is available on request for office customers. The application, location schedule and loss history are attached.",
        [
            (
                "01",
                "A",
                "10 Alder Way, Dayton OH",
                3000000,
                1000000,
                "Joisted masonry",
                "Yes",
            ),
            (
                "01",
                "B",
                "10 Alder Way, Dayton OH",
                1500000,
                500000,
                "Noncombustible",
                "Yes",
            ),
            (
                "02",
                "A",
                "22 Moss St, Lima OH",
                2500000,
                1000000,
                "Noncombustible",
                "Yes",
            ),
            (
                "03",
                "A",
                "8 Bay Way, Toledo OH",
                4000000,
                1000000,
                "Noncombustible",
                "Yes",
            ),
            (
                "04",
                "A",
                "14 Summit Ln, Akron OH",
                3000000,
                1000000,
                "Noncombustible",
                "Yes",
            ),
            (
                "05",
                "A",
                "17 Pine St, Canton OH",
                4000000,
                2000000,
                "Noncombustible",
                "Yes",
            ),
        ],
        [
            ("P-0038", "Dayton water damage, 12 Mar 2024", "Closed", 42000, 0),
            ("G-0097", "Toledo visitor injury, 08 Aug 2026", "Open", 8000, 32000),
        ],
    ),
    (
        "NCP-204",
        "Apex Office Supply Inc",
        "Mina Patel",
        "North Canal Partners",
        "08:47",
        28,
        OFFICE,
        no_install,
        "Finished office desks and chairs in sealed cartons",
        "Please consider property and GL for Apex for February 1. Both locations are included. Customers make their own installation arrangements. Could you confirm interest by 4 pm Eastern on December 16?",
        [
            (
                "10",
                "1",
                "41 Garden Ave, Dublin OH",
                5500000,
                2400000,
                "Noncombustible",
                "Yes",
            ),
            ("20", "1", "12 Arc Lane, Hilliard OH", 3200000, 900000, "Masonry", "Yes"),
        ],
        [],
    ),
    (
        "RWB-906",
        "Meridian Distribution LLC",
        "Lee Chen",
        "Ridgeway Brokerage",
        "09:05",
        41,
        OFFICE,
        no_install,
        "Boxed furniture and spare fittings",
        "Could we have an indication for both lines by Thursday morning Eastern? I requested the loss runs from our incumbent. I will send them once they come in.",
        [("01", "A", "71 Clay Rd, Marion OH", 6100000, 1900000, "Masonry", "Yes")],
        None,
    ),
    (
        "BAS-390",
        "Northlake Interiors LLC",
        "Theo Woods",
        "Bay Agency Services",
        "09:26",
        32,
        "We manufacture upholstered furniture on-site in Akron and distribute office furniture.",
        no_install,
        "Upholstery workroom and finished chairs in the same building",
        "One building houses our client’s workshop and stock. Please review the property and general liability requests separately and get back to me by Friday at noon ET.",
        [
            (
                "01",
                "A",
                "21 Oak Lane, Akron OH",
                7200000,
                3100000,
                "Joisted masonry",
                "Yes",
            )
        ],
        [("P-2101", "Akron broken window, 04 Feb 2025", "Closed", 4100, 0)],
    ),
    (
        "NCP-207",
        "Summit Commercial Furnishings Inc",
        "Mina Patel",
        "North Canal Partners",
        "10:12",
        72,
        OFFICE,
        no_install,
        "Office furniture, wrapped and palletised",
        "Can you offer property terms this week? Please also confirm interest in GL. Your team may handle each line separately. The locations file is in whole US dollars.",
        [
            (
                "A1",
                "1",
                "38 East Loop, Dayton OH",
                9000000,
                4700000,
                "Noncombustible",
                "Yes",
            ),
            (
                "B2",
                "1",
                "79 Garden Walk, Troy OH",
                8000000,
                6300000,
                "Noncombustible",
                "Yes",
            ),
        ],
        [],
    ),
    (
        "BAS-402",
        "Brookfield Furnishings LLC",
        "Theo Woods",
        "Bay Agency Services",
        "10:43",
        25,
        OFFICE,
        "No. Customers contract directly with independent installers.",
        "Finished office chairs in original factory packaging",
        "We need a single package. Brookfield hires an outside installer and invoices customers for the work. Could you let me know if both lines are a fit by 11 am ET Wednesday?",
        [("01", "A", "3 Prospect Ct, Lima OH", 4450000, 1550000, "Masonry", "Yes")],
        [("G-4102", "Lima visitor fall, 17 Nov 2025", "Closed", 14000, 0)],
    ),
    (
        "NCP-215",
        "Cedar Office Supply LLC",
        "Mina Patel",
        "North Canal Partners",
        "12:35",
        26,
        OFFICE,
        no_install,
        "Boxed desks and office chairs",
        "Please quote both lines together. One building, no installation services. Could you send terms today?",
        [("01", "A", "14 Elm Road, Toledo OH", 6800000, 3200000, "Masonry", "Yes")],
        [],
    ),
    (
        "RWB-925",
        "Harbor Workplace Supply Inc",
        "Lee Chen",
        "Ridgeway Brokerage",
        "13:02",
        115,
        OFFICE,
        no_install,
        "Palletised office equipment and desks",
        "Please consider a combined package for both warehouses. Values include stock in each contents figure.",
        [
            (
                "01",
                "A",
                "35 Canal Street, Toledo OH",
                18000000,
                7000000,
                "Noncombustible",
                "Yes",
            ),
            (
                "02",
                "A",
                "17 Grove Road, Dayton OH",
                20000000,
                6000000,
                "Masonry",
                "Yes",
            ),
        ],
        [],
    ),
    (
        "BAS-417",
        "Beacon Office Systems LLC",
        "Theo Woods",
        "Bay Agency Services",
        "13:26",
        18,
        OFFICE,
        "We subcontract all fitting and invoice customers for it.",
        "Desks and chairs in sealed cartons",
        "Please quote as one package. The fitting crew is independent, but Beacon signs their contract.",
        [("01", "A", "21 Park Road, Lima OH", 5200000, 2000000, "Masonry", "Yes")],
        [],
    ),
]


def document(path, brand, title, name, ref, groups):
    c = Canvas(str(path), pagesize=(612, 792), invariant=True)
    c.setTitle(f"{title} | {name}")
    c.setAuthor(brand)

    def text(x, y, label, size=10, bold=False, color="#192F3A"):
        face = "Helvetica-Bold" if bold else "Helvetica"
        if x + c.stringWidth(label, face, size) > 574 or y < 30:
            raise ValueError(label)
        c.setFillColor(HexColor(color))
        c.setFont(face, size)
        c.drawString(x, y, label)

    def line(y):
        c.setStrokeColor(HexColor("#CFDAD9"))
        c.line(40, y, 572, y)

    text(40, 742, brand, 13, True)
    text(438, 742, "SYNTHETIC EXHIBIT", 10, True, "#166655")
    line(725)
    text(40, 679, title, 23, True)
    text(40, 654, name + "   /   " + ref, 12)
    y = 610
    for i, (heading, entries) in enumerate(groups, 1):
        text(40, y, f"{i:02}     {heading.upper()}", 10, True, "#166655")
        line(y - 9)
        y -= 30
        for label, value in entries:
            text(40, y, label, 10, False, "#466077")
            for part in simpleSplit(value, "Helvetica-Bold", 10.5, 366):
                text(200, y, part, 10.5, True)
                y -= 14
            y -= 10
        y -= 16
    if y < 57:
        raise ValueError("Page overflow")
    line(62)
    text(
        40,
        40,
        "Fictional businesses and records    /    USD    /    No coverage bound",
        9,
    )
    text(538, 40, "1 of 1", 9)
    c.showPage()
    c.save()


def workbook(path, name, rows, revision=1, alternate=False):
    wb = Workbook()
    wb.properties.creator = "Commercial submissions"
    wb.properties.created = datetime(2026, 12, 14)
    sh = wb.active
    sh.title = "Sites" if alternate else "Locations"
    headers = [
        "Site ID",
        "Building ID",
        "Address",
        "Building USD",
        "Contents incl. stock USD",
        "Construction",
        "Sprinklered",
    ]
    widths = [14, 18, 36, 22, 31, 26, 18]
    order = [2, 0, 1, 5, 4, 3, 6] if alternate else list(range(7))
    sh.append(
        [
            name
            + f"    /    Statement of values    /    USD    /    01 Feb 2027    /    Rev {revision}    /    Synthetic"
        ]
    )
    sh.merge_cells("A1:G1")
    for row in [headers, *rows]:
        sh.append([row[j] for j in order])
    for idx, column in enumerate(order, 1):
        sh.column_dimensions[get_column_letter(idx)].width = widths[column]
    for n, line in enumerate(sh.rows, 1):
        sh.row_dimensions[n].height = 34 if n == 1 else 25
        for cell in line:
            color = (
                "182D43"
                if n == 1
                else "14675B"
                if n == 2
                else "EEF5F5"
                if n % 2
                else "FFFFFF"
            )
            cell.fill = PatternFill("solid", fgColor=color)
            cell.font = Font(
                name="Calibri",
                size=11,
                bold=n <= 2,
                color="FFFFFF" if n <= 2 else "182D43",
            )
            numeric = n > 2 and order[cell.column - 1] in (3, 4)
            cell.alignment = Alignment(
                vertical="center", indent=1, horizontal="right" if numeric else "left"
            )
            if numeric:
                cell.number_format = '"$"#,##0'
    sh.freeze_panes = "C3"
    sh.auto_filter.ref = f"A2:G{sh.max_row}"
    sh.sheet_view.showGridLines = False
    sh.sheet_properties.pageSetUpPr.fitToPage = True
    sh.page_setup.orientation = "landscape"
    sh.page_setup.fitToWidth = 1
    sh.page_setup.fitToHeight = 1
    # Stable fixture bytes let ingestion distinguish replay from replacement.
    stream = BytesIO()
    wb.save(stream)
    with ZipFile(stream) as z, ZipFile(path, "w") as out:
        for item in z.infolist():
            raw = z.read(item)
            if item.filename == "docProps/core.xml":
                raw = re.sub(
                    rb"(<dcterms:modified[^>]*>)[^<]+",
                    rb"\g<1>2026-12-14T00:00:00Z",
                    raw,
                )
            item.date_time = (2026, 12, 14, 0, 0, 0)
            out.writestr(item, raw, compress_type=ZIP_DEFLATED)


def emit(case):
    ref, name, contact, agency, time, sales, ops, install, stock, note, rows, losses = (
        case
    )
    folder = ROOT / ref
    folder.mkdir(parents=True, exist_ok=True)
    cities = list(dict.fromkeys(r[2].split(", ")[1][:-3] for r in rows))
    document(
        folder / "application.pdf",
        agency,
        "Commercial application",
        name,
        ref,
        [
            (
                "Account",
                [
                    ("Requested term", TERM),
                    ("Operations", ops),
                    ("Projected annual sales", f"${sales:,},000,000 USD"),
                ],
            ),
            (
                "Commercial property",
                [
                    (
                        "Coverage requested",
                        "Buildings and contents including stock, per schedule",
                    ),
                    (
                        "Owned warehouse sites",
                        f"{len(cities)} in Ohio   /   " + ", ".join(cities),
                    ),
                    ("Storage", stock),
                    (
                        "Valuation requested",
                        "Replacement cost on buildings, subject to terms",
                    ),
                ],
            ),
            (
                "Commercial general liability",
                [
                    ("Basis", "Occurrence"),
                    ("Limits", "$1M each occurrence / $2M general aggregate"),
                    ("Products & completed work", "$2M aggregate requested"),
                    ("Installation or service", install),
                    (
                        "Prior losses",
                        "Reports requested from carrier"
                        if losses is None
                        else "See attached report for both lines",
                    ),
                ],
            ),
        ],
    )
    attachments = [folder / "application.pdf", folder / "values.xlsx"]
    workbook(
        attachments[1],
        name,
        rows[:-1] if ref == "RWB-841" else rows,
        alternate=ref.startswith("NCP"),
    )
    if losses is not None:
        groups = [
            (
                "Report scope",
                [
                    (
                        "Issue date",
                        "14 Sep 2026" if ref == "NCP-207" else "07 Dec 2026",
                    ),
                    (
                        "Valuation date",
                        "10 Sep 2026" if ref == "NCP-207" else "01 Dec 2026",
                    ),
                    (
                        "Coverage period",
                        "01 Sep 2021 through 10 Sep 2026"
                        if ref == "NCP-207"
                        else "01 Dec 2021 through 01 Dec 2026",
                    ),
                    ("Basis", "Gross loss only. Expenses and recoveries excluded."),
                ],
            )
        ]
        for code, title in [("P", "Property"), ("G", "General liability")]:
            entries = []
            for ident, desc, status, paid, reserve in losses:
                if ident.startswith(code):
                    entries.extend(
                        [
                            ("Claim " + ident, desc + " / " + status),
                            ("Paid / outstanding", f"${paid:,} / ${reserve:,}"),
                            ("Incurred", f"${paid + reserve:,}"),
                        ]
                    )
            entries.append(
                (
                    "Other claims" if entries else "Claims",
                    "None reported during the stated period",
                )
            )
            groups.append((title, entries))
        attachments.append(folder / "loss-history.pdf")
        document(
            attachments[-1],
            "Stonepath Indemnity",
            "Loss history by coverage",
            name,
            ref,
            groups,
        )

    domain = agency.split()[0].lower() + ".example"

    def message(path, body, files, day, clock, num, parent=None):
        m = EmailMessage(policy=SMTP)
        m["From"] = f"{contact} <{contact.split()[0].lower()}@{domain}>"
        m["To"] = "newbusiness@tarnfield.example"
        m["Subject"] = (
            "Re: " if parent is not None else ""
        ) + f"{ref} | {name} | Property + GL"
        m["Message-ID"] = f"<{ref.lower()}-{num}@{domain}>"
        if parent is not None:
            m["In-Reply-To"] = f"<{ref.lower()}-{parent}@{domain}>"
        m["Date"] = datetime.fromisoformat(f"2026-12-{day}T{clock}:00-05:00")
        m.set_content(body + "\n\n" + contact + "\n" + agency + " | Synthetic exercise")
        for file in files:
            m.add_attachment(
                file.read_bytes(),
                maintype="application",
                subtype="pdf" if file.suffix == ".pdf" else XLSX,
                filename=file.name,
            )
        if files:
            m.set_boundary(f"tarnfield-{ref}-{num}")
        path.write_bytes(m.as_bytes())

    message(folder / "broker.eml", note, attachments, 14, time, 0)
    if ref == "NCP-207":
        replies = folder / "replies"
        replies.mkdir(exist_ok=True)
        fresh = replies / "loss-history.pdf"
        groups[0][1][:3] = [
            ("Issue date", "14 Dec 2026"),
            ("Valuation date", "11 Dec 2026"),
            ("Coverage period", "01 Sep 2021 through 11 Dec 2026"),
        ]
        document(
            fresh, "Stonepath Indemnity", "Loss history by coverage", name, ref, groups
        )
        message(
            replies / "refresh.eml",
            "The carrier has issued an updated report for both lines. Please replace the September report.",
            [fresh],
            14,
            "15:10",
            1,
            0,
        )
    if ref == "BAS-402":
        replies = folder / "replies"
        replies.mkdir(exist_ok=True)
        message(
            replies / "installer.eml",
            "Correction to my earlier note. I checked the contract. Customers sign directly with the installer. Brookfield neither hires the installer nor invoices for that work. Please keep the package together.",
            [],
            14,
            "15:30",
            1,
            0,
        )
    if ref == "RWB-841":
        replies = folder / "replies"
        replies.mkdir(exist_ok=True)
        revised = replies / "values.xlsx"
        workbook(revised, name, rows, revision=2)
        message(
            replies / "01.eml",
            "Canton should be included. Please replace the previous schedule with the attached file. Could you still let me know about both lines by Wednesday noon Eastern?",
            [revised],
            15,
            "08:35",
            1,
            0,
        )
        message(
            replies / "02.eml",
            "Customers contract directly with independent installers. Elmstead does not install or subcontract work.",
            [],
            15,
            "14:00",
            2,
            1,
        )
        message(
            replies / "alternative.eml",
            "Attached is the replacement schedule including Canton. Please replace the earlier schedule in full. Customers contract directly with independent installers. Elmstead does not install or subcontract work.",
            [revised],
            14,
            "13:40",
            3,
            0,
        )


if __name__ == "__main__":
    for case in cases:
        emit(case)
    from variations import generate

    generate()
