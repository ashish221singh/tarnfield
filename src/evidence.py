"""Index the bounded, synthetic input formats. No implied underwriting interpretations."""

import re
from email import policy
from email.parser import BytesParser
from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook
from pypdf import PdfReader
from pypdf.errors import PdfReadError


class DamagedPDF(ValueError):
    """Unable to read the PDF container, distinct from an image-only page."""


def read_mail(raw):
    if not raw or len(raw) > 30_000_000:
        raise ValueError("Check message size")
    mail = BytesParser(policy=policy.default).parsebytes(raw)
    if not all(mail.get(k) for k in ("Message-ID", "Subject", "From", "Date")):
        raise ValueError("Missing message identity")
    if any(
        len(mail.get_all(k, [])) > 1
        for k in ("Message-ID", "Subject", "From", "Date", "In-Reply-To")
    ):
        raise ValueError("Conflicting message headers")
    if len(mail["From"].addresses) != 1 or not mail["From"].addresses[0].domain:
        raise ValueError("Verify the sender")
    if not mail["Date"].datetime or mail["Date"].datetime.tzinfo is None:
        raise ValueError("Missing timezone")
    body = mail.get_body(("plain",))
    if body is None:
        raise ValueError("Plain text required")
    files = [
        (a.get_filename(), a.get_payload(decode=True)) for a in mail.iter_attachments()
    ]
    if len(files) > 24 or any(
        not name
        or name in {".", ".."}
        or re.search(r"[/\\\x00-\x1f]", name)
        or data is None
        for name, data in files
    ):
        raise ValueError("Check attachment names or count")
    if len({name.strip().casefold() for name, _ in files}) != len(files):
        raise ValueError("Duplicate attachment names")
    return {
        "mid": str(mail["Message-ID"]),
        "parent": str(mail.get("In-Reply-To", "")),
        "sender": mail["From"].addresses[0].addr_spec,
        "subject": str(mail["Subject"]),
        "received": mail["Date"].datetime,
        "body": body.get_content().strip(),
        "attachments": files,
    }


def index(name, raw):
    if name.lower().endswith(".pdf"):
        try:
            pdf = PdfReader(BytesIO(raw), strict=True)
            if pdf.is_encrypted:
                raise ValueError("Protected PDF")
            pages = {str(i): p.extract_text() for i, p in enumerate(pdf.pages, 1)}
        except PdfReadError as exc:
            raise DamagedPDF from exc
        if not pages:
            raise DamagedPDF
        missing = [i for i, text in pages.items() if not text.strip()]
        if missing:
            return {
                "pages": {i: text for i, text in pages.items() if i not in missing},
                "manual_pages": missing,
            }
        return {"pages": pages}
    if not name.lower().endswith(".xlsx"):
        raise ValueError("Unsupported format")
    with ZipFile(BytesIO(raw)) as z:
        if len(set(z.namelist())) != len(z.namelist()):
            raise ValueError("Duplicate workbook parts")
        if sum(f.file_size for f in z.infolist()) > 10_000_000:
            raise ValueError("Workbook too large")
    wb = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        if len(wb.sheetnames) != 1:
            raise ValueError("Check multiple sheets")
        s = wb.active
        if not s.max_row or s.max_row > 2000 or s.max_column > 50:
            raise ValueError("Check sheet dimensions")
        cells = {}
        for row in s:
            for c in row:
                if c.value is None:
                    continue
                if c.data_type in ("f", "e"):
                    raise ValueError("Verify formula or cell error")
                cells[c.coordinate] = c.value
        if not cells:
            raise ValueError("Empty sheet")
        return {"sheet": s.title, "cells": cells}
    finally:
        wb.close()


def table(record):
    """Map explicitly labelled whole-dollar fields by name. Never infer unknown layouts by position."""
    from openpyxl.utils.cell import coordinate_from_string

    fields = {
        "Site ID": "site",
        "Building ID": "building",
        "Address": "address",
        "Building USD": "building_usd",
        "Contents incl. stock USD": "contents_usd",
        "Construction": "construction",
        "Sprinklered": "sprinklered",
    }
    fields = {k.casefold(): v for k, v in fields.items()} | {
        "location id": "site",
        "bldg id": "building",
        "site address": "address",
        "building value usd": "building_usd",
        "contents including stock usd": "contents_usd",
        "construction type": "construction",
        "sprinkler protection": "sprinklered",
    }
    byrow = {}
    for cell, value in record["cells"].items():
        col, row = coordinate_from_string(cell)
        byrow.setdefault(row, {})[col] = value
    # Reject alternative scales and currencies even when the label contains "USD".
    title = str(byrow.get(1, {}).get("A", ""))
    units = [s.strip().upper() for s in title.split("/")[1:]]
    if (
        set(byrow.get(1, {})) != {"A"}
        or units.count("USD") != 1
        or re.search(
            r"\b(?:CAD|EUR|GBP|thousands?|millions?|billions?|000s?|k|mm|scaled)\b|[£€]",
            " ".join(units),
            re.IGNORECASE,
        )
    ):
        raise ValueError("Check currency")
    headers = {
        col: fields.get(" ".join(str(value).casefold().split()))
        for col, value in byrow.get(2, {}).items()
    }
    if set(headers) != set("ABCDEFG") or set(headers.values()) != set(fields.values()):
        raise ValueError("Review schedule mapping")
    if not any(i > 2 for i in byrow) or any(
        set(values) - set(headers) for i, values in byrow.items() if i > 2
    ):
        raise ValueError("Check schedule rows")
    return [
        dict(
            {h: values.get(col) for col, h in headers.items()},
            source=f"{record['sheet']}!A{i}:G{i}",
        )
        for i, values in sorted(byrow.items())
        if i > 2
    ]


def case_subject(message):
    """Preserve the original MIME bytes. Derive routing keys only from agreeing evidence."""
    subject = message["subject"]
    parts = subject.split(" | ")
    if len(parts) == 3 and all(s.strip() for s in parts):
        return subject
    matches = []
    for name, raw in message["attachments"]:
        if not name.lower().endswith(".pdf"):
            continue
        try:
            page = index(name, raw)["pages"].get("1", "")
        except (ValueError, PdfReadError):
            continue
        rows = [" ".join(line.split()) for line in page.splitlines()]
        if len(rows) < 3:
            continue
        if rows[1] == "Commercial application" and " / " in rows[2]:
            applicant, ref = rows[2].rsplit(" / ", 1)
        elif rows[1] == "New business request" and rows[0]:
            ref, applicant = rows[0].split()[-1], rows[2]
        else:
            continue
        if (
            not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{2,63}", ref)
            or not applicant
            or "|" in applicant
            or not all(
                re.search(
                    r"(?<![\w-])" + re.escape(value) + r"(?![\w-])",
                    subject,
                    re.IGNORECASE,
                )
                for value in (applicant, ref)
            )
        ):
            raise ValueError("Confirm broker reference and applicant")
        matches.append((ref, applicant))
    if len(matches) != 1:
        raise ValueError("Check application identity before routing")
    ref, applicant = matches[0]
    return f"{ref} | {applicant} | {subject.replace(' | ', ' / ')}"
