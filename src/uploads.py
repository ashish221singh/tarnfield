"""Adapt a reviewer-supplied test email to the same evidence and agent contracts."""

import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime
from hashlib import sha256
from pathlib import Path

from .rules import GUIDE, ROOT, at_receipt
from .workflow import reason, require

LIMIT = 3 * 1024 * 1024


def unpack(form, files):
    require(
        set(form) == {"applicant", "email", "body", "consent"}
        and all(len(form.getlist(k)) == 1 for k in form)
        and form["consent"] == "test",
        "Use only synthetic or de-identified test data and confirm sharing with Lyzr.",
    )
    applicant, email, body = (form[k].strip() for k in ("applicant", "email", "body"))
    require(
        1 < len(applicant) <= 120
        and "=?" not in applicant
        and not re.search(r"[|<>\x00-\x1f\u202a-\u202e\u2066-\u2069]", applicant),
        "Enter the insured’s business name.",
    )
    require(
        len(email) <= 160
        and len(email.split("@")[0]) <= 64
        and ".." not in email
        and re.fullmatch(
            r"[A-Za-z0-9_%+-]+(?:\.[A-Za-z0-9_%+-]+)*@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}",
            email,
        ),
        "Enter a broker email address.",
    )
    require(
        12 <= len(body) <= 6000 and "\x00" not in body,
        "Paste the broker’s request in 12–6,000 characters.",
    )
    attachments = files.getlist("documents")
    require(
        set(files) == {"documents"} and 1 <= len(attachments) <= 3,
        "Choose one to three PDF or XLSX documents.",
    )
    names = set()
    indexed = []
    mail = EmailMessage()
    mail["From"] = email
    mail["Date"] = format_datetime(datetime.now(UTC))
    mail.set_content(body)
    digest = sha256(json.dumps([applicant, email, body]).encode())
    for file in attachments:
        name = file.filename or ""
        ext = Path(name).suffix.lower().lstrip(".")
        require(
            ext in ("pdf", "xlsx")
            and len(name) <= 100
            and "=?" not in name
            and name == name.strip()
            and not re.search(r"[/\\<>\x00-\x1f\u202a-\u202e]", name),
            "Choose a PDF or XLSX with a simple filename.",
        )
        require(
            name.casefold() not in names, "Give each document a different filename."
        )
        names.add(name.casefold())
        raw = file.read(LIMIT + 1)
        require(
            0 < len(raw) <= LIMIT, "Each attachment must be nonempty and at most 3 MB."
        )
        digest.update(sha256(raw).digest())
        try:
            result = subprocess.run(
                [sys.executable, "-m", "src.upload_index", ext],
                cwd=ROOT,
                input=raw,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=10,
                env={
                    k: os.environ[k]
                    for k in ("PATH", "LANG", "TMPDIR")
                    if k in os.environ
                },
                check=True,
            )
            ev = json.loads(result.stdout)
        except (ValueError, subprocess.SubprocessError, OSError) as exc:
            raise ValueError(
                f"{name} could not be processed safely. Try a smaller export."
            ) from exc
        require("error" not in ev, name + " · " + ev.get("error", ""))
        require(
            "\\u0000" not in json.dumps(ev), "Remove invalid text from the document."
        )
        indexed.append(ev)
        mail.add_attachment(
            raw,
            maintype="application",
            subtype="pdf"
            if ext == "pdf"
            else "vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=name,
        )
    require(
        sum(len(json.dumps(e)) for e in indexed) <= 54000,
        "Use fewer pages or rows. The documents exceed the analysis limit.",
    )
    ref = "UP-" + digest.hexdigest()[:12].upper()
    mail["Subject"] = f"{ref} | {applicant} | Broker submission"
    mail["Message-ID"] = f"<{ref}@upload.invalid>"
    raw_mail = mail.as_bytes()
    from .evidence import read_mail

    parsed = read_mail(raw_mail)
    require(
        parsed["subject"] == f"{ref} | {applicant} | Broker submission"
        and parsed["sender"] == email
        and [x[0] for x in parsed["attachments"]] == [f.filename for f in attachments],
        "Check business name, email and filenames for unsupported characters.",
    )
    return ref, raw_mail, indexed


def adapt(message, indexed):
    """Only the existing reconciled layouts qualify for the full decision workflow."""
    from . import checks, intake
    from .evidence import table
    from .packet import dossier
    from .reader import reader_input

    _, applicant, _ = message["subject"].split(" | ")
    docs = [
        {"filename": n, "ordinal": i, "evidence": ev, "problem": None}
        for i, ((n, _), ev) in enumerate(
            zip(message["attachments"], indexed, strict=True), 1
        )
    ]
    row = {
        "revision": 1,
        "files": docs,
        "received": message["received"].isoformat(),
        "sender": message["sender"],
        "body": message["body"],
    }
    snap = {
        "messages": [row],
        "subject": message["subject"],
        "revision": 1,
        "deliveries": [],
        "reviews": [],
    }
    current = at_receipt(message["received"]) is not None
    try:
        data = dossier([row])
        form = next(d for d in docs if "r1-a" + str(d["ordinal"]) == data["form"])
        lines = [
            " ".join(x.split()) for x in form["evidence"]["pages"]["1"].splitlines()
        ]
        reference = (
            lines[2].rsplit(" / ", 1)[1]
            if lines[1] == "Commercial application"
            else lines[0].split()[-1]
        )
        require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{2,63}", reference), "Reference")
        native = {"mode": "structured", "reference": reference}
        packet = reader_input(dict(snap, upload=native))
        hints = intake.hints(snap)
        if (
            current
            and not data["unsupported"]
            and len(data["schedules"]) == 1
            and len(data["reports"]) <= 1
            and checks._identity(packet)
            and not hints["scan"]
            and hints["industry"] in GUIDE["industries"]
            and applicant.casefold() in form["evidence"]["pages"]["1"].casefold()
            and all(len(table(e)) <= 35 for e in indexed if "cells" in e)
        ):
            list(checks._loss_amounts(packet))
            return native
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        StopIteration,
        ArithmeticError,
    ):
        pass
    # Preserve unfamiliar sheets as individually traceable, read-only cell text.
    for e in indexed:
        if "cells" in e:
            cells = e.pop("cells")
            e["pages"] = {
                "1": e["sheet"]
                + "\n"
                + "\n".join(f"{k}  {v}" for k, v in cells.items())
            }
    return {"mode": "source_review", **({} if current else {"policy_pending": True})}


def source_checks(snap):
    pending = snap.get("upload", {}).get("policy_pending", False)
    return {
        "mode": "source_review",
        "guide": snap["guide"],
        "rules": {} if pending else GUIDE["rules"],
        "application": "",
        "schedules": {},
        "reports": {},
        "claims": [],
        "requested_cities": [],
        "issues": [],
        "limits_usd": {},
        "authority": {
            "decision": "human_only",
            "verified_amount_band": None,
            "complete_inventory": False,
            "limits_usd": {} if pending else GUIDE["property_limit"],
            "referral_grounds": [],
        },
    }


def review_status(history):
    notes = [e for e in history if e["kind"] in ("source_handoff", "source_reviewed")]
    return notes, ("sarah", "morgan", None)[len(notes)]


def handoff(workflow, actor, command, b):
    notes, owner = review_status(workflow._history())
    require(
        actor == owner
        and command == ("source_handoff" if not notes else "source_reviewed"),
        "Only the current reviewer can record this step. Unmapped submissions cannot be quoted or declined.",
    )
    workflow._log(1, command, actor, reason=reason(b.get("why", "")))
