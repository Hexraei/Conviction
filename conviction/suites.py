"""Two red-team suites, side by side, each labelled with where its number comes from.

Our suite measures the rules we wrote against the cases we thought of. An independent
reviewer's suite measures the same rules against cases we did not. A reader who sees only
one of those numbers cannot tell a good screen from a lucky case list, so the payload the
page reads carries both, and the outside one only once its artifact is committed in this
tree, with that path beside the number.
"""

from __future__ import annotations

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXTERNAL_SUITE = os.path.join(ROOT, "docs", "external-suite.json")


def _read(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def suites(report: dict) -> dict:
    """Both suites side by side: ours always, the outside one only with its artifact."""
    block = report.get("cases") or {}
    rows = block.get("rows") or []
    missed = [f"{r['id']}: {r['name']}" for r in rows if not r["pass"]]
    items = [
        {
            "id": "desk",
            "label": "Our red-team suite",
            "author": "written by this desk, against the cases we thought of",
            "artifact": "conviction/casebook.py",
            "cases": block.get("total", len(rows)),
            "caught": block.get("passed", 0),
            "missed": len(missed),
            "named_misses": missed,
        }
    ]
    external = _read(EXTERNAL_SUITE)
    artifact = str(external.get("artifact") or "")
    if artifact and os.path.exists(os.path.join(ROOT, artifact)):
        items.append(
            {
                "id": "external",
                "label": str(external.get("label") or "An independent suite"),
                "author": str(
                    external.get("author")
                    or "an independent reviewer, outside this repository"
                ),
                "artifact": artifact,
                "cases": int(external.get("cases") or 0),
                "caught": int(external.get("caught") or 0),
                "missed": int(external.get("missed") or 0),
                "named_misses": [str(m) for m in external.get("named_misses") or []],
            }
        )
    return {
        "framing": (
            "Our suite measures the rules we wrote against the cases we thought of; an "
            "independent suite measures the same rules against cases we did not, which is why "
            "the two numbers differ."
        ),
        "items": items,
    }
