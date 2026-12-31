"""Build the read-only input for the Lyzr reader. No network or model output here."""

from .evidence import table
from .rules import reconcile


def reader_input(snapshot):
    manifest = {}

    def add(key, **entry):
        if key in manifest:
            raise ValueError("Duplicate evidence ID")
        manifest[key] = {"source_id": key, **entry}

    for message in snapshot["messages"]:
        prefix = f"r{message['revision']}"
        add(
            prefix + "-email",
            kind="email",
            sender=message["sender"],
            received=message["received"],
            text=message["body"],
        )
        for doc in message["files"]:
            key = f"{prefix}-a{doc['ordinal']}"
            data = doc["evidence"]
            name = doc["filename"]
            if doc["problem"]:
                add(key, kind="unreadable", filename=name, issue=doc["problem"])
            elif "cells" in data:
                rows = table(data)
                sites = sorted({row["address"] for row in rows})
                counts = reconcile(rows, sites)
                add(
                    key,
                    kind="sheet",
                    filename=name,
                    sheet=data["sheet"],
                    checked_sheet_inventory={
                        "distinct_sites_on_this_sheet": counts["sites"],
                        "buildings_on_this_sheet": counts["buildings"],
                        "site_addresses": sites,
                        "scope": "This attachment only. Requested scope and replacement status require separate evidence.",
                    },
                    cells=data["cells"],
                )
                for row in rows:
                    add(key + "-" + row["source"], kind="row", parent=key, values=row)
            else:
                for page, text in data["pages"].items():
                    add(key + "-p" + page, kind="page", filename=name, text=text)
                for page in data.get("manual_pages", []):
                    add(
                        key + "-p" + page,
                        kind="unreadable",
                        filename=name,
                        issue="Image-only page",
                    )
    for i, entry in enumerate(snapshot["deliveries"], 1):
        add(f"delivery-{i}", kind="simulated_delivery", details=entry)
    for i, entry in enumerate(snapshot["reviews"], 1):
        add(
            f"review-{i}",
            kind="human_review",
            current=entry["revision"] == snapshot["revision"],
            details=entry,
        )
    return {
        **snapshot.get("upload", {}),
        "subject": snapshot["subject"],
        "revision": snapshot["revision"],
        "sources": list(manifest.values()),
    }
