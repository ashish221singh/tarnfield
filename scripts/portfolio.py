"""Build the live exercise from source exhibits plus fictional broker and risk records.
Run python -m scripts.portfolio. No conclusions or routing metadata in broker files.
"""

from datetime import datetime
from email.message import EmailMessage
from email.policy import SMTP
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from scripts.generate import XLSX, cases, document, workbook
from src.evidence import read_mail

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "samples-v5"
# Deadline, broker note, business mix, premises, controls, contract/claims detail, placement.
RISKS = {
    "RWB-841": (
        "Wed, noon",
        "Could you let me know by Wednesday noon Eastern if you can consider both lines? All five warehouses should be included. Installation is available on request for office customers.\n\nThe buyer took over the Canton unit on November 30. Finance sent the attached export before the leaseback closed, so please flag any locations you cannot match. Dayton has a separate returns building. The application, location schedule and loss history are attached.",
        "Regional office dealer since 2008. Projected sales of $36m include $23m of dealer orders and $13m of direct corporate sales. 94 employees. No fabrication.",
        "Dayton A is a 38,000 sq ft warehouse built in 1998. Dayton B is a detached 14,000 sq ft returns center. Canton entered the portfolio on 30 November. Its appraisal is being reconciled.",
        "Monitored wet pipes at the established sites. Confirm Canton inspection separately. Storage on racks up to 16 ft. No flammable finishes stored.",
        "After P-0038, the Dayton riser was replaced and low-temperature alarms were installed. The Toledo visitor in G-0097 entered the loading area. New pedestrian barriers are in place. The adjuster has not released the reserve.",
        "New lender requires evidence for all owned buildings before funding. Request a $10,000 property deductible. No pricing authority granted to the broker.",
    ),
    "NCP-204": (
        "Wed, 4 PM",
        "Can you confirm interest in both lines by 4 pm Eastern on December 16? The board meets the following morning to shortlist carriers.\n\nDublin dispatches new orders and Hilliard takes returns. The same stock moves between them, so we valued it at its usual overnight location. Customers make their own installation arrangements. Please flag any problem with the February 1 start.",
        "Founded 2012. 61 staff. Annual sales forecast $28m, split between contract desks (65%) and seating (35%). Orders go to schools and professional offices.",
        "Dublin is a 54,000 sq ft steel-frame building from 2006. Hilliard occupies 29,000 sq ft of masonry construction built in 1999. Both owned. The Hilliard roof membrane was replaced in 2021.",
        "Both facilities have monitored sprinkler flow alarms. Returns stay in a fenced inspection bay. Damaged lithium battery accessories are rejected at the dock.",
        "Customers hire and pay their installers directly. Apex gives delivery drivers no assembly instructions. A receiving discrepancy log reconciles inter-site transfers every Friday.",
        "Current carrier is exiting the region. Broker requests an appetite indication before obtaining final lender wording. Current building deductible $5,000.",
    ),
    "RWB-906": (
        "Thu morning",
        "Could we have an indication for both lines by Thursday morning Eastern? Our client is moving from a group program to a standalone policy. I requested the loss runs from our incumbent. I will send them once they come in.\n\nThe controller remembers a burst pipe in the packing area in 2023. She cannot confirm the final cost or whether the group deductible absorbed it. Please keep this open until we have a carrier statement.",
        "Marion distribution business acquired by management in July. The same operating LLC retained its employees and inventory. 82 employees and projected sales of $41m.",
        "71 Clay Rd is a 58,000 sq ft masonry warehouse built in 1988. Roof replaced in 2019. A heated packing room adjoins the west wall.",
        "Sprinkler valves monitored off-site. Freeze alarm wired to the dispatch desk after a 2023 pipe incident. Night supervisor records weekend temperatures.",
        "The parent arranged prior insurance. A separate ledger for the LLC is being prepared. The controller's notes exclude loss adjustment costs and do not establish final claim status.",
        "Requested $10,000 property deductible. The bank wants evidence of standalone coverage before the group program ends on February 1.",
    ),
    "BAS-390": (
        "Fri, noon",
        "Please review property and general liability separately and let me know by Friday at noon ET. One building houses the workshop and finished stock.\n\nProduction moved back in-house in July. The prior policy describes a distributor, which is why I’m sending the revised application. I have asked the plant manager for the separation details and the latest sprinkler inspection.",
        "The Akron plant ships finished furniture and manufactures upholstered chairs. Projected sales $32m, of which $7.2m comes from upholstered products. Two shifts and 77 employees.",
        "21 Oak Lane, 64,000 sq ft, joisted masonry from 1994. A cutting and sewing line occupies the north bay. The south bay stores chairs in cartons.",
        "Foam blocks arrive weekly. Staff use water-based adhesive. The maintenance log records a sprinkler test in October. The plan supplied at renewal predates the new production line.",
        "P-2101 relates to a broken window after a delivery cart struck the loading entrance. Guards were fitted in March 2025. The applicant does not install at customer sites.",
        "Buyer would accept separate carriers. Please assess the premises as currently occupied, including the production area.",
    ),
    "NCP-207": (
        "This week",
        "Can you offer property terms this week? Please also confirm interest in GL. Your team may handle each line separately. The locations file is in whole US dollars.\n\nWe moved the staging operation to Troy in October. The attached loss statement is the last one I had on file before the move. A refreshed valuation has been requested. Stock at Troy is included in contents.",
        "72 million USD forecast sales, 141 employees. Contract furnishing for multi-office fit-outs. All orders are supplied boxed. No installation contracts.",
        "38 East Loop is an 88,000 sq ft steel-frame warehouse. 79 Garden Walk is a 76,000 sq ft staging facility built in 2017. Title on both properties is held by the insured.",
        "Monitored sprinkler systems. The Troy inspection on 18 October covered the existing storage layout. The next inspection will include the new staging racks.",
        "Third-party haulers collect completed orders at the gate. Troy staff scan each pallet before release. Inventory was reallocated between sites on 15 October.",
        "Property financing expires first. The buyer wants property terms at a $25,000 deductible and can wait for liability pricing.",
    ),
    "BAS-402": (
        "Wed, 11 AM",
        "We need a single package. Brookfield hires an outside installer and invoices customers for the work. Could you let me know if both lines are a fit by 11 am ET Wednesday?\n\nThat is how the salesperson described a recent school order. I have not yet seen the signed work order. The distribution agreement renews next month and the district needs to know who will carry the completed-work exposure.",
        "Privately owned dealer with 49 staff. Projected sales of $25m include $8m from schools. The balance is commercial furniture supply. Deliveries within Ohio.",
        "Lima distribution center built in 2004. 42,000 sq ft of masonry construction. Roof inspected September 2026. A small sample area is open by appointment.",
        "Monitored wet system, marked loading lanes and visitor sign-in. Driver collections are scheduled outside showroom hours.",
        "Sales staff introduce buyers to independent installers. The sample purchase order lists furniture only. G-4102 involved a wet entrance mat. A drainage strip was installed after the incident.",
        "The school district wants a single certificate for property and liability. Client prefers a $5,000 deductible and one renewal date.",
    ),
    "NCP-215": (
        "Today",
        "Please quote both lines together. One building, no installation services. Could you send terms today? The purchase committee meets tomorrow and wants to compare the property deductible on equal terms.\n\nWe updated the stock figure after the November count. The $3.2m contents figure already includes the seasonal uplift and the office equipment. Please use the attached schedule in whole dollars.",
        "31 employees. Forecast sales $26m. Repeat orders from campus purchasing departments account for 58% of revenue. The rest is boxed seating and desks sold to dealers.",
        "14 Elm Road, Toledo. 56,000 sq ft masonry building completed 2015. Building valuation dated 27 November 2026. The premises have no public retail counter.",
        "Monitored sprinklers tested 4 November. Stock is palletized to 12 ft. Charging bays are separated from the main aisles.",
        "Contents include $2.8m maximum inventory and $400,000 equipment. The November count already includes peak stock. Deliveries finish at the customer's dock.",
        "Compare at a $10,000 property deductible with occurrence-based GL. Renewal is February 1. No change in occupancy or ownership.",
    ),
    "RWB-925": (
        "Thu, 3 PM",
        "Please quote a combined package for both warehouses by Thursday at 3 pm ET. The incumbent reduced its capacity after a portfolio review. Building values are from the December appraisal, and each contents figure already includes stock.\n\nOur lender asked whether both sites can be considered together. If you need a location survey before terms, let me know which address to prioritize.",
        "Operating since 1996 with 215 staff. Projected revenue $115m. National distribution of desks and modular storage. No production or installation.",
        "Toledo is a 159,000 sq ft distribution hub built in 2011. Dayton is a 172,000 sq ft masonry facility with a 2020 roof. Both locations receive overnight freight.",
        "Sprinklers and monitored fire alarms at both sites. Toledo has 20 ft racks. Current water test is available for Toledo. The Dayton engineer visit is set for January 7.",
        "Toledo contents include $6.1m stock and $900,000 equipment. Dayton includes $5.3m stock and $700,000 equipment. Overflow stock is held at Dayton.",
        "Lender wants replacement cost on both buildings. Requested deductible $50,000 each property occurrence. Both sites are pledged against the same facility.",
    ),
    "BAS-417": (
        "Tue, 2 PM",
        "Please quote as one package by Tuesday at 2 pm ET. The fitting crew is independent, but Beacon signs their contract.\n\nThe new office-park account requires the furniture and fitting on a single invoice. I have a certificate from the crew, although the current one expires before the requested start. Is the attached scope enough for an initial review?",
        "18 employees and $18m forecast sales. The insured supplies office systems to commercial tenants. Subcontract fitting accounts for $1.6m of gross billings.",
        "21 Park Road, Lima. Warehouse of 46,000 sq ft built in 2009. Masonry walls, steel deck, roof covering updated in 2022. Boxed inventory only.",
        "Wet sprinkler system serviced in August. A locked cage near dispatch holds hardware kits. No sawing or welding at the warehouse.",
        "Beacon signs the fitting contract and bills the buyer. The crew anchors desks and partitions. Its insurance certificate expires January 15. Renewal evidence is pending.",
        "Client wants one package. The office-park contract requires evidence of completed operations before access to the building.",
    ),
    "ME-110": (
        "Wed, 3 PM",
        "Can we get separate terms by Wednesday at 3 pm ET? They keep upholstered seating at the warehouse. A third party handles fitting if needed. Loss runs attached. I don't recall any losses this year.\n\nPage two came through the carrier portal as a scan. The broker file is also missing the protection survey. I can get both from the account team if needed.",
        "Kent wholesale distributor. Forecast sales $37m and 73 employees. Finished upholstered seating is delivered in sealed cartons. No cutting or sewing.",
        "18 Larch Way, 102,000 sq ft, occupied since 2018. Building plan shows an enclosed dock and a second shift receiving area. The current construction survey has been requested.",
        "Nightly security rounds recorded at dispatch. The broker is waiting for the inspection log and confirmation of sprinkler coverage.",
        "Contract deliveries are released to a transport company. Fitting is separately arranged. No executed sample contract is attached to this submission.",
        "Existing property deductible $15,000. Purchasing will consider property and liability offers independently.",
    ),
    "ME-112": (
        "Tue, noon",
        "Please keep both lines together. The $2M is what the landlord wants. Our client thinks the claim was closed but I've asked the carrier for an update.\n\nCould we have a view by Tuesday noon ET? The warehouse is owned. The landlord is for the new showroom concession, which only needs liability coverage. The kitchen supplier introduces a local contractor on larger orders.",
        "Wholesale sale of commercial cooking equipment, projected sales $19m. 43 employees. No appliances are connected or tested at the warehouse.",
        "51 Clover Lane, Muncie IN. 39,000 sq ft distribution center built 2001. Metal roof replaced in 2020. Appliances remain in factory packaging.",
        "Monitored wet system, monthly valve checks and protected gas-cylinder cage outdoors. Propane cylinders are supplied empty.",
        "The showroom requires $2m each occurrence. Field connections are quoted separately by the licensed trade. The account file does not establish who signs that contract.",
        "Loss statement exported from the former broker portal. The controller recalls a visitor fall in March. Final status and the outstanding amount await carrier confirmation.",
    ),
    "ME-115": (
        "Fri, 10 AM",
        "Looking for a steer on the two sites by Friday at 10 am ET. They stopped making chairs at the depot. If the workshop is a problem, could you still look at the rest? No changes to the location list yet.\n\nThe current insurer took over in February 2022. I requested the earlier period from the outgoing carrier and a breakdown of the changes in operations.",
        "Projected sales $48m. 96 employees split between production, dispatch and sales. Newark manufactures chairs. Zanesville distributes finished products.",
        "Newark workshop, 37,000 sq ft, built in 1992. Zanesville depot, 97,000 sq ft, built in 2014. Each site has its own dispatch entrance.",
        "Both locations are sprinklered. The workshop uses enclosed foam storage. The depot has marked rack aisles and forklift separation.",
        "Customers contract directly for fitting. The last depot production machine was removed in October. The Newark cutting line remains in service.",
        "The buyer is considering separate location placements. Both buildings remain on the submitted schedule pending written instruction.",
    ),
}

FOLLOWUPS = {
    "RWB-906": (
        "carrier",
        "I have the loss runs for the operating company. The 2023 pipe claim was paid under the parent policy. The attached statement covers both lines for this entity.",
    ),
    "BAS-390": (
        "layout",
        "The plant manager confirmed the building use. Cutting and upholstery share the same undivided building as the finished stock. Joisted masonry, fully sprinklered. The October test passed. Manufacturing continues in the north bay.",
    ),
    "ME-110": (
        "clear",
        "Please replace the scan with this searchable carrier copy. I missed the November dock injury in my first note. The survey confirms building use as finished storage only, masonry construction with full sprinkler protection. Customers sign directly with the fitting contractor.",
    ),
    "ME-115": (
        "sites",
        "The attached consolidated report includes the previous carrier period. Building use is unchanged at Newark, with upholstery production and storage. Zanesville is now storage only. Both buildings are masonry and fully sprinklered. Please keep both locations on the schedule.",
    ),
}


def appendix(path, ref, name, sections):
    out = BytesIO()
    c = Canvas(out, pagesize=(612, 792), invariant=True)

    def text(label, y, size=11, bold=False, color="#263a45"):
        c.setFillColor(HexColor(color))
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(44, y, label)

    text(
        "COMMERCIAL LINES     /     SUPPLEMENTAL INFORMATION", 742, 10, True, "#166655"
    )
    text(name, 695, 19, True)
    text(f"{ref}     /     Account interview, 10 December 2026     /     USD", 667)
    y = 620
    for heading, detail in zip(
        [
            "Operations and revenue",
            "Premises and occupancy",
            "Protection and maintenance",
            "Contracts and loss control",
            "Placement notes",
        ],
        sections,
        strict=True,
    ):
        c.setStrokeColor(HexColor("#d1d9da"))
        c.line(44, y + 17, 566, y + 17)
        text(heading, y - 4, 12, True, "#116357")
        y -= 26
        for line in simpleSplit(detail, "Helvetica", 11, 512):
            text(line, y)
            y -= 16
        y -= 33
    assert y >= 40
    text(
        "Broker interview record    /    Synthetic exercise    /    Subject to verification",
        34,
        9,
    )
    c.save()
    pdf = PdfWriter()
    pdf.append(PdfReader(path))
    pdf.append(PdfReader(out))
    pdf.add_metadata(
        {
            "/Title": name + " | Application and interview",
            "/Author": "Commercial placements",
        }
    )
    with path.open("wb") as f:
        pdf.write(f)


def report(path, ref, name):
    claims = {
        "ME-110": (
            "GL-448",
            "Loading dock injury, 06 Nov 2026 / Open",
            "$2,500 / $7,500",
            "$10,000",
        ),
        "RWB-906": (
            "P-372",
            "Marion pipe burst, 16 Jan 2023 / Closed",
            "$28,600 / $0",
            "$28,600",
        ),
    }
    group = [
        (
            "Report scope",
            [
                ("Issue date", "14 Dec 2026"),
                ("Valuation date", "12 Dec 2026"),
                ("Coverage period", "01 Dec 2021 through 12 Dec 2026"),
                (
                    "Basis",
                    "Consolidated carrier history. Expenses and recoveries excluded.",
                ),
            ],
        )
    ]
    for code, line in [("P", "Property"), ("G", "General liability")]:
        loss = claims.get(ref)
        entries = []
        if loss and loss[0].startswith(code):
            ident, note, amount, total = loss
            entries = [
                ("Claim " + ident, note),
                ("Paid / outstanding", amount),
                ("Incurred", total),
            ]
        entries.append(
            (
                "Other claims" if entries else "Claims",
                "None reported during the stated period",
            )
        )
        group.append((line, entries))
    document(
        path,
        "Alder Mutual" if ref.startswith("ME-") else "Stonepath Indemnity",
        "Loss history by coverage",
        name,
        ref,
        group,
    )


def emit(folder, source, ref, filename, note, files, received, mid, parent=""):
    m = EmailMessage(policy=SMTP)
    m["From"] = source["body"].splitlines()[-2] + " <" + source["sender"] + ">"
    m["To"] = "newbusiness@tarnfield.example"
    m["Subject"] = ("Re: " if parent else "") + source["subject"]
    m["Date"] = received
    m["Message-ID"] = mid
    if parent:
        m["In-Reply-To"] = parent
    m.set_content(note + "\n\n" + "\n".join(source["body"].splitlines()[-2:]))
    for file in files:
        m.add_attachment(
            file.read_bytes(),
            maintype="application",
            subtype="pdf" if file.suffix == ".pdf" else XLSX,
            filename=file.name,
        )
    if files:
        m.set_boundary("exhibit-" + ref + "-" + filename)
    (folder / filename).write_bytes(m.as_bytes())


def generate():
    inventories = {x[0]: x[-2] for x in cases}
    for ref, (due, note, *sections) in RISKS.items():
        src = ROOT / "samples-v4" / ref
        dest = OUT / ref
        dest.mkdir(parents=True, exist_ok=True)
        source = read_mail((src / "broker.eml").read_bytes())
        name = source["subject"].split(" | ")[1]

        def version(mid):
            return mid.replace("@", "-portfolio@")

        mid = version(source["mid"])
        files = []
        for filename, raw in source["attachments"]:
            path = dest / filename
            path.write_bytes(raw)
            if filename in ("application.pdf", "request.pdf"):
                appendix(path, ref, name, sections)
            if filename == "values.xlsx":
                rows = inventories[ref]
                workbook(
                    path,
                    name,
                    rows[:-1] if ref == "RWB-841" else rows,
                    alternate=ref.startswith("NCP"),
                )
            files.append(path)
        emit(
            dest,
            source,
            ref,
            "broker.eml",
            note + "\n\nReply requested: " + due + " ET",
            files,
            source["received"],
            mid,
        )
        replies = dest / "replies"
        for original in (src / "replies").glob("*.eml"):
            replies.mkdir(exist_ok=True)
            reply = read_mail(original.read_bytes())
            files = []
            for filename, raw in reply["attachments"]:
                path = replies / filename
                path.write_bytes(raw)
                files.append(path)
            note = reply["body"].rsplit("\n", 2)[0].strip()
            if ref == "ME-112" and original.stem == "resend":
                note += "\n\nI checked the last two job orders with the controller. Customers sign directly with the local trade contractor and pay its invoice. The distributor only makes the introduction."
            emit(
                replies,
                source,
                ref,
                original.name,
                note,
                files,
                reply["received"],
                version(reply["mid"]),
                version(reply["parent"]),
            )
        if ref in FOLLOWUPS:
            replies.mkdir(exist_ok=True)
            key, answer = FOLLOWUPS[ref]
            files = []
            if key != "layout":
                files = [
                    replies
                    / (
                        "experience.pdf"
                        if ref.startswith("ME-")
                        else "loss-history.pdf"
                    )
                ]
                report(files[0], ref, name)
            emit(
                replies,
                source,
                ref,
                key + ".eml",
                answer,
                files,
                datetime.fromisoformat("2026-12-14T16:40:00-05:00"),
                mid.replace("@", "-followup@"),
                mid,
            )


if __name__ == "__main__":
    generate()
