"""Regenerate the read-only UI fixture from the initial synthetic emails."""

import json

from src.evidence import DamagedPDF, index, read_mail
from src.rules import ROOT


def message(path):
    mail = read_mail(path.read_bytes())
    ref, name, lines = mail["subject"].split(" | ")
    broker, agency = mail["body"].splitlines()[-2:]
    documents = []
    for filename, content in mail["attachments"]:
        try:
            data = index(filename, content)
        except DamagedPDF:
            data = {"damaged": True}
        documents.append({"file": filename, **data})
    return {
        "id": ref,
        "name": name,
        "lines": lines,
        "contact": broker,
        "agency": agency.split(" | ")[0],
        "time": mail["received"].strftime("%H:%M"),
        "body": mail["body"].rsplit(broker, 1)[0].strip(),
        "docs": documents,
    }


if __name__ == "__main__":
    rows = sorted(
        (message(p) for p in (ROOT / "samples-v4").glob("*/broker.eml")),
        key=lambda m: m["time"],
    )
    (ROOT / "examples" / "study" / "samples.js").write_text(
        "const samples = " + json.dumps(rows, indent=2) + ";\n", encoding="utf-8"
    )
