"""python -m src.demo [seed|list|partial|complete|alternative|unclear|resend|refresh|installer|inspect|assess|snapshot|reader|checks|trial|work|action|audit]"""

import argparse
import json
import sys

from .reader import reader_input
from .rules import ROOT
from .store import Store, connect, initialize


def seed(store):
    for path in sorted((ROOT / "samples-v4").glob("*/broker.eml")):
        store.ingest(path.read_bytes())


def recorded(s):
    """Replay on an exact content match only. Do not run inference on startup."""
    for path in sorted((ROOT / "config").glob("*-recording.json")):
        _replay_fixture(s, json.loads(path.read_text()))


def _replay_fixture(s, sample):
    from . import checks, preparer
    from .desk import roster
    from .workflow import Workflow

    r = next(
        (r for r in roster(s) if r["subject"] == sample["packet"]["subject"]), None
    )
    if not r:
        return
    prepared = checks.prepare(s, r["id"], 1)
    t = prepared["trigger"]
    if any(
        json.loads(t[k]) != sample[key]
        for k, key in [("reader_input", "packet"), ("checks", "checks")]
    ):
        return
    result = preparer.replay(checks.replay(t, sample["reader"]), sample["preparer"])
    if result["ready"]:
        Workflow(s, r["id"])._log(
            1,
            "agent_report",
            "superflow",
            models=sample["models"],
            replay=True,
            guide=prepared["snapshot"][2],
            reason=result["reason"],
            reader_output=sample["reader"],
            handoff=json.loads(result["handoff"]),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=[
            "seed",
            "list",
            "partial",
            "complete",
            "alternative",
            "unclear",
            "resend",
            "inspect",
            "refresh",
            "installer",
            "assess",
            "snapshot",
            "reader",
            "checks",
            "trial",
            "work",
            "action",
            "audit",
        ],
    )
    parser.add_argument("--workspace", default="demo-v4")
    parser.add_argument("--ref")
    parser.add_argument("--revision", type=int)
    parser.add_argument("--actor", help="Local demo profile for action or audit")
    parser.add_argument("--sequence", type=int, help="Recorded decision to inspect")
    args = parser.parse_args()
    with connect() as db:
        initialize(db)
        store = Store(db, args.workspace)
        if args.command == "seed":
            seed(store)
        rows = store.query(
            """SELECT c.id,c.subject,c.revision FROM cases c JOIN inbox i ON
            i.workspace=c.workspace AND i.case_id=c.id AND i.revision=1
            WHERE c.workspace=%s ORDER BY i.received,c.subject"""
        ).fetchall()
        if args.command in ("list", "seed"):
            for row in rows:
                print(f"r{row['revision']}  {row['subject']}")
            return
        matching = list(
            (ROOT / "samples-v4").glob("*/replies/" + args.command + ".eml")
        )
        ref = args.ref or (
            matching[0].parents[1].name
            if len(matching) == 1
            else rows[0]["subject"].split(" | ")[0]
            if rows
            else None
        )
        row = next(
            (r for r in rows if ref and r["subject"].startswith(ref + " |")), None
        )
        if not row:
            parser.error("Seed this workspace and use an existing reference")
        if args.command in ("work", "action", "audit"):
            from .workflow import Workflow

            w = Workflow(store, row["id"])
            try:
                if args.command == "action":
                    # Explicit allow-list. Model runs, policy writes and arbitrary methods
                    # cannot be invoked through the user action interface.
                    actions = {
                        "ask": w.ask,
                        "resolve": w.resolve,
                        "review": w.review,
                        "approve_split": w.approve_split,
                        "decide": w.decide,
                        "accept": w.accept,
                        "respond": w.respond,
                    }
                    body = json.load(sys.stdin)
                    command = actions[body.pop("command")]
                    command(body.pop("snapshot"), args.actor, **body)
                if args.command == "audit":
                    data = w.audit(args.actor, args.sequence)
                else:
                    data = w.view(row["revision"])
                print(json.dumps(data, indent=2))
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                parser.error(str(exc))
            return
        if args.command in ("checks", "trial"):
            from .checks import prepare
            from .studio import trial

            rev = args.revision or row["revision"]
            if args.command == "checks":
                print(
                    json.dumps(
                        json.loads(prepare(store, row["id"], rev)["trigger"]["checks"]),
                        indent=2,
                    )
                )
            else:
                result = trial(store, row["id"], rev)
                print(
                    json.dumps(
                        {
                            "ready": result["ready"],
                            "reason": result["reason"],
                        }
                    )
                )
            return
        if args.command == "reader":
            print(
                json.dumps(
                    reader_input(
                        store.snapshot(row["id"], args.revision or row["revision"])
                    ),
                    indent=2,
                )
            )
            return
        if args.command in ("assess", "snapshot"):
            print(
                json.dumps(
                    getattr(store, args.command)(
                        row["id"], args.revision or row["revision"]
                    ),
                    indent=2,
                )
            )
            return
        if args.command == "inspect":
            print(
                json.dumps(
                    store.packet(row["id"], args.revision or row["revision"]), indent=2
                )
            )
            return
        file, expected = {
            "partial": ("01", 1),
            "complete": ("02", 2),
            "alternative": ("alternative", 1),
            "unclear": ("unclear", 1),
            "resend": ("resend", 1),
            "refresh": ("refresh", 1),
            "installer": ("installer", 1),
        }[args.command]
        raw = (ROOT / "samples-v4" / ref / "replies" / (file + ".eml")).read_bytes()
        try:
            _, rev = store.ingest(
                raw, case=row["id"], expected=expected, confirmed=True
            )
        except ValueError as e:
            parser.error(str(e) + " — use a fresh workspace for a different path")
        print(f"{ref} · message revision {rev}")


if __name__ == "__main__":
    main()
