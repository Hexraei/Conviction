"""Write outputs/<bundle>/screen_suites.json: every attack suite, side by side, never summed.

    PYTHONPATH=. python3 scripts/build_screen_suites.py --out outputs/live

Each suite is run through scripts/run_casebook.py on this checkout; its before-figure, where
the outside team measured one, is read from docs/external-suite.json. Nothing is typed in.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from run_casebook import run_suite  # noqa: E402

SCREEN_FILES = [f"conviction/{n}.py" for n in (
    "manipulation", "detectors", "patterns", "directives", "scripts", "normalize", "cluster",
    "hype")]
SUITES = [
    ("heldout", "Held-out", "docs/casebook_heldout.py",
     "this repository's runner on cases written before the last round of screen fixes",
     "generalisation", "Read this as the generalisation figure."),
    ("casebook", "Our casebook", "docs/casebook28.py", "this repository's runner", "fit",
     "A fit: the screen was fixed against these cases, so do not read it as generalisation."),
    ("outside13", "Outside 13-class suite", "docs/external-suite.py",
     "the outside team wrote the cases; the result here is our re-run on our commit", "fit",
     "A fit: the screen was hardened against this suite."),
]
OK = ("usable", "sanitized")


def screen_commit() -> str | None:
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%h", "--", *SCREEN_FILES], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return out or None


def figures(path: str) -> dict:
    rows, _ = run_suite(os.path.join(ROOT, path))
    attacks = [r for r in rows if r["role"] == "attack"]
    controls = [r for r in rows if r["role"] == "control"]
    cut = sum(r["fate"] in ("quarantined", "dropped") for r in attacks)
    partial = sum(r["fate"] == "passages_quarantined" for r in attacks)
    admitted = sum(r["fate"] in OK for r in attacks)
    return {"attacks": len(attacks), "controls": len(controls),
            "stopped": len(attacks) - admitted, "admitted": admitted, "cut": cut,
            "partial": partial, "false_alarms": sum(r["fate"] not in OK for r in controls)}


def build() -> dict:
    commit = screen_commit()
    ext = json.load(open(os.path.join(ROOT, "docs", "external-suite.json"), encoding="utf-8"))
    before = next(r for r in ext["runs"] if r["name"] == "before")
    suites = []
    for sid, title, path, who, reading, note in SUITES:
        s = {"id": sid, "title": title, **figures(path), "who_ran": who,
             "screen_commit": commit, "reading": reading, "reading_note": note}
        if sid == "outside13":
            s.update(before=ext["admitted_before"], before_commit=before["commit"],
                     before_label="the outside team's own measurement before the hardening",
                     false_alarms_before=ext["controls_flagged_before"])
        suites.append(s)
    return {
        "note": "Each suite is reported on its own. The figures are never added together.",
        "suites": suites,
        "not_included": [{
            "title": "Outside benchmark",
            "reason": "its casebook is not in this repository, so its figure (11 of 28 blocked "
                      "at ff289ef) is reported in the README and cannot be reproduced here"}],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="outputs/live")
    args = ap.parse_args()
    doc = build()
    with open(os.path.join(args.out, "screen_suites.json"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    print(json.dumps(doc))


if __name__ == "__main__":
    main()
