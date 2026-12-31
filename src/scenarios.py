"""Synthetic mailbox adapter. Editorial descriptions are never underwriting inputs."""

import json
from functools import lru_cache

from .evidence import read_mail
from .store import ROOT

FOLDER = ROOT / "samples-v5"
CATALOG = FOLDER / "catalog.json"
STORIES = json.loads(CATALOG.read_text()) if CATALOG.is_file() else {}


def original(ref):
    if ref not in STORIES:
        raise ValueError("Unknown sample")
    return (FOLDER / ref / "broker.eml").read_bytes()


@lru_cache(maxsize=1)
def _threads():
    result = {}
    for ref, story in STORIES.items():
        for folder in [ROOT / "samples-v4", FOLDER]:
            for key in story["replies"]:
                path = folder / ref / "replies" / (key + ".eml")
                if not path.exists():
                    continue
                msg = read_mail(path.read_bytes())
                result.setdefault((ref, msg["parent"]), {})[path.stem] = (
                    story["replies"][path.stem],
                    path,
                )
    return result


def replies(ref, snap):
    if ref not in STORIES:
        return {}
    parent = snap["messages"][-1]["message_id"]
    return {k: v[0] for k, v in _threads().get((ref, parent), {}).items()}


def reply_bytes(ref, snap, key):
    return _threads()[ref, snap["messages"][-1]["message_id"]][key][1].read_bytes()


@lru_cache(maxsize=1)
def library():
    result = []
    for ref, story in STORIES.items():
        message = read_mail(original(ref))
        request, sender, agency = message["body"].rsplit("\n", 2)
        result.append(
            {
                "id": ref,
                "name": message["subject"].split(" | ")[1],
                "contact": sender.strip(),
                "agency": agency.split(" | ")[0].strip(),
                "message": request.strip(),
                "files": [n for n, _ in message["attachments"]],
                "received": message["received"].isoformat(),
                "reply": bool(story["replies"]),
                **{k: story[k] for k in ["topic", "summary", "path"]},
            }
        )
    return result
