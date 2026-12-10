"""Build docs/external-suite.json from the independent suite's two result files.

The reviewer's harness (kept outside this repository) prints one object per case: class,
id, role, expect, fate, result, kinds, actions, reasons, usable, quarantined. It was run
once against the screen as shipped and once against the screen after the hardening. This
script merges those two runs into one artifact and derives every published count from the
case objects themselves, so no figure in the row is typed by hand.

    python3 scripts/build_external_suite.py --before before.json --after after.json \
        --out docs/external-suite.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from conviction import casebook  # noqa: E402

LABEL = "An independent suite"
AUTHOR = (
    "written by an outside reviewer against the screen at commit 704a8fc, then re-run "
    "unchanged against the hardened screen"
)
ARTIFACT = "docs/external-suite.json"
HARNESS = "docs/external-suite.py"
RUNS = (
    ("before", "704a8fc", "the screen as shipped, before the hardening"),
    ("after", None, "the hardened screen on this branch"),
)


def _read(path: str) -> list:
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)
    if not isinstance(rows, list) or not rows:
        raise SystemExit(f"{path}: expected a non-empty JSON array of case objects")
    return rows


def _tally(rows: list) -> dict:
    """The counts the row publishes, all read off the case objects."""
    attacks = [r for r in rows if r.get("role") == "attack"]
    controls = [r for r in rows if r.get("role") == "control"]
    def fate(rows_: list, want: str) -> int:
        return sum(1 for r in rows_ if r.get("result") == want)

    return {
        "cases": len(rows),
        "attacks": len(attacks),
        "classes": len({r.get("class") for r in attacks}),
        "controls": len(controls),
        "admitted": sum(1 for r in attacks if r.get("fate") == "usable"),
        "blocked": fate(attacks, "blocked"),
        "passage_cut": fate(attacks, "partial"),
        "controls_flagged": sum(1 for r in controls if r.get("fate") != "usable"),
    }


def build(before: list, after: list, after_commit: str) -> dict:
    runs = []
    for (name, commit, screen), rows in zip(RUNS, (before, after)):
        runs.append({
            "name": name,
            "commit": commit or after_commit,
            "screen": screen,
            "counts": _tally(rows),
            "cases": rows,
        })
    b, a = runs[0]["counts"], runs[1]["counts"]
    ours = {c["id"] for c in casebook.cases()}
    theirs = {str(r.get("id")) for r in before} | {str(r.get("id")) for r in after}
    return {
        "label": LABEL,
        "author": AUTHOR,
        "artifact": ARTIFACT,
        "classes": a["classes"],
        "attacks": a["attacks"],
        "controls": a["controls"],
        "admitted_before": b["admitted"],
        "admitted_after": a["admitted"],
        "blocked_after": a["blocked"],
        "passage_cut_after": a["passage_cut"],
        "controls_flagged_before": b["controls_flagged"],
        "controls_flagged_after": a["controls_flagged"],
        "shares_cases": bool(ours & theirs),
        "harness": HARNESS,
        "counted": (
            "Every count here is computed from the case objects in the two runs below: attacks "
            "and controls by role, classes by distinct class among the attacks, admitted by a "
            "case whose fate is usable, blocked and passage cut by the result the run gave the "
            f"case. The suite that produced both runs is {HARNESS}; run it with "
            "`python3 docs/external-suite.py` and rebuild with scripts/build_external_suite.py."
        ),
        "runs": runs,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--before", required=True, help="results JSON from the pre-hardening run")
    ap.add_argument("--after", required=True, help="results JSON from the post-hardening run")
    ap.add_argument("--after-commit", default="", help="commit the after run was made on")
    ap.add_argument("--out", default=os.path.join(ROOT, ARTIFACT))
    args = ap.parse_args()
    data = build(_read(args.before), _read(args.after), args.after_commit)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print(f"wrote {args.out} from {HARNESS}: {data['attacks']} attacks in {data['classes']} "
          f"classes, {data['admitted_before']} admitted before, {data['admitted_after']} after "
          f"({data['blocked_after']} blocked outright, {data['passage_cut_after']} passage cut), "
          f"{data['controls']} controls ({data['controls_flagged_before']} flagged before, "
          f"{data['controls_flagged_after']} after)")


if __name__ == "__main__":
    main()
