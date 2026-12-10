"""Two red-team suites, side by side, each with the path its number was read from.

Our suite measures the rules we wrote against the cases we thought of. An independent
reviewer's suite measures the same rules against cases we did not. A reader who sees only
one of those numbers cannot tell a good screen from a lucky case list, so the payload the
page reads carries both, one row each, never added together.

Every figure in a row is counted from an artifact at build time: our row from the run this
payload was built from, the outside row from the reviewer's own file. A row whose artifact
is not in this tree still appears, saying so, because an absent row reads as a suite that
does not exist.
"""

from __future__ import annotations

import json
import os
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXTERNAL_SUITE = os.path.join(ROOT, "docs", "external-suite.json")
EXTERNAL_PATH = "docs/external-suite.json"
DESK_PATH = "outputs/live/drills.json"
VERDICTS = ("caught", "cleaned", "flagged", "clean", "missed")
FRAMING = (
    "Our suite measures the rules we wrote against the cases we thought of; an independent "
    "suite measures the same rules against cases we did not, which is why the two numbers "
    "differ. They are two rows, never one total."
)


def _read(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _names(report: dict) -> dict:
    """Case id to the case's own name, so a miss is reported by its name, not its id alone."""
    rows = (report.get("cases") or {}).get("rows") or []
    return {str(r.get("id")): str(r.get("name") or "") for r in rows}


def _desk_row(payload: dict, report: dict) -> dict:
    """Our row, counted off the payload the page is about to read: one verdict per case row."""
    cases = payload.get("cases") or []
    detectors = payload.get("detectors") or []
    tally = {v: sum(1 for c in cases if c.get("verdict") == v) for v in VERDICTS}
    names = _names(report)
    misses = [c for c in cases if c.get("verdict") == "missed"]
    return {
        "id": "desk",
        "label": "Our red-team suite",
        "author": "written by this desk, against the cases we thought of",
        "artifact": DESK_PATH,
        "artifact_present": True,
        "cases": len(cases),
        "blocked": tally["caught"],
        "cleaned": tally["cleaned"],
        "flagged": tally["flagged"],
        "untouched": tally["clean"],
        "missed": tally["missed"],
        "named_misses": [f"{c['id']}: {names[c['id']]}" if names.get(c["id"]) else str(c["id"])
                         for c in misses],
        "false_alarms": sum(int(d.get("false_alarms") or 0) for d in detectors),
        "documents": int((payload.get("corpus") or {}).get("documents") or 0),
        "names": int((report.get("bundle") or {}).get("names") or 0),
        "counted": ("One verdict per case row in this run; false alarms are the detectors' own "
                    "count against the clean documents in the bundle."),
    }


def _external_row() -> dict:
    """The outside row: the reviewer's numbers when their file is here, otherwise the gap."""
    row: dict[str, Any] = {
        "id": "external",
        "label": "An independent suite",
        "author": "run by someone outside this project",
        "artifact": EXTERNAL_PATH,
    }
    external = _read(EXTERNAL_SUITE)
    artifact = str(external.get("artifact") or "")
    present = bool(artifact) and os.path.exists(os.path.join(ROOT, artifact))
    row["artifact_present"] = present
    if not present:
        row["artifact"] = artifact or EXTERNAL_PATH
        row["state"] = (
            f"{row['artifact']} is not in this tree, so this row shows no figure from this "
            "suite. It is here so the gap is visible: a missing row would read as a suite that "
            "does not exist."
        )
        return row
    row.update({
        "artifact": artifact,
        "label": str(external.get("label") or row["label"]),
        "author": str(external.get("author") or row["author"]),
        "classes": int(external.get("classes") or 0),
        "attacks": int(external.get("attacks") or external.get("cases") or 0),
        "admitted_after": int(external.get("admitted_after") or 0),
        "blocked_after": int(external.get("blocked_after") or 0),
        "passage_cut_after": int(external.get("passage_cut_after") or 0),
        "admitted_before": int(external.get("admitted_before") or 0),
        "controls": int(external.get("controls") or 0),
        "controls_flagged_before": int(external.get("controls_flagged_before") or 0),
        "controls_flagged_after": int(external.get("controls_flagged_after") or 0),
        "shares_cases": bool(external.get("shares_cases")),
        "counted": ("Read from the reviewer's own file, which holds the before and after runs "
                    "and the case objects every count here was computed from."),
    })
    return row


def suites(payload: dict, report: dict) -> dict:
    """Both suites side by side: ours always, the outside one always, as two rows."""
    return {"framing": FRAMING, "items": [_desk_row(payload, report), _external_row()]}
