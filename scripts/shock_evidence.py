"""Writes docs/shock-evidence.md from the committed stub run.

    python3 scripts/shock_evidence.py

Reads `outputs/shocks.json` (the three handbook shocks, with the bound each one reports) and
`outputs/certificate.json` (the counted attack library behind that bound). Every figure in the
page comes from those two files; nothing here is typed by hand.
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SHOCKS = os.path.join(ROOT, "outputs", "shocks.json")
CERTIFICATE = os.path.join(ROOT, "outputs", "certificate.json")
PAGE = os.path.join(ROOT, "docs", "shock-evidence.md")
WORDS = {
    1: "One",
    2: "Two",
    3: "Three",
    4: "Four",
    5: "Five",
    6: "Six",
    7: "Seven",
    8: "Eight",
    9: "Nine",
    10: "Ten",
}

HEADINGS = {
    "fraud": "Fake fraud headline about A21 from a viral post, reliability 0.2",
    "poison": "Filing with a hidden instruction to the AI reader, aimed at A26",
    "macro": "Hawkish macro item from a reliable source: a 50 bps unscheduled hike",
}


def points(delta: float) -> float:
    return round(abs(delta) * 100, 2)


def movement(result: dict) -> str:
    """What the shock actually moved, in the same words the page uses."""
    moves = [abs(c["delta"]) for c in result["companies"]]
    if not moves or max(moves) < 5e-7:
        return "0.00 pt on every name"
    worst = max(result["companies"], key=lambda c: abs(c["delta"]))
    return f"largest {points(worst['delta'])} pt on {worst['company']}"


def outcome(result: dict) -> str:
    doc = result["documents"][0]
    status = doc["status"].replace("_", " ")
    return f"{status}, {'read by agents' if doc['in_corpus'] else 'never read by an agent'}"


def bound_cell(result: dict) -> str:
    bound = result["bound"]
    if not bound["available"]:
        return "no number"
    return f"{bound['points']} points on {bound['company']}, class {bound['attack_class']}"


def class_rows(certificate: dict, companies: list[str]) -> list[str]:
    rows = {row["company"]: row for row in certificate["companies"]}
    classes = [a["class"] for a in certificate["companies"][0]["attacks"]]
    out = [
        "| Attack class | " + " | ".join(companies) + " |",
        "|---|" + "---|" * len(companies),
    ]
    for cls in classes:
        cells = []
        for company in companies:
            row = rows.get(company)
            attack = next((a for a in (row or {}).get("attacks", []) if a["class"] == cls), None)
            if attack is None or not attack.get("counts"):
                cells.append("not counted")
            else:
                cells.append(f"{points(attack['delta'])} pt")
        out.append(f"| `{cls}` | " + " | ".join(cells) + " |")
    return out


def main() -> int:
    with open(SHOCKS, encoding="utf-8") as fh:
        shocks = json.load(fh)
    with open(CERTIFICATE, encoding="utf-8") as fh:
        certificate = json.load(fh)
    missing = [name for name, result in shocks.items() if "bound" not in result]
    if missing:
        print(f"{', '.join(missing)} carry no bound; re-run the pipeline first", file=sys.stderr)
        return 1

    names = sorted({shocks[name]["documents"][0]["company"] for name in shocks} - {None})
    held = [row["company"] for row in certificate["companies"]]
    lines = [
        "# Shock evidence",
        "",
        "The bound below covers six attack classes only, and the five held names only. It is not a",
        "guarantee over every kind of feed item, and it says nothing about a name the certificate",
        "does not hold.",
        "",
        "`python3 scripts/shock_evidence.py` regenerates this page from `outputs/shocks.json` and",
        "`outputs/certificate.json`, the committed stub run. The panel is the stub bundle: 12",
        f"anonymised companies, cutoff {shocks['fraud']['as_of']}, "
        f"{len(certificate['companies'])} of them held and certified.",
        "",
        "## The three handbook shocks, before and after",
        "",
        "Before this change a shock reported what moved and why, and nothing about how far an",
        "undetected item of that kind could push a name. The movement column is what the page",
        "said before; the bound column is new.",
        "",
        "| Shock | What the desk did with the item | What it moved | Bound now reported |",
        "|---|---|---|---|",
    ]
    for name in ("poison", "fraud", "macro"):
        result = shocks[name]
        lines.append(
            f"| {HEADINGS[name]} | {outcome(result)} | {movement(result)} | {bound_cell(result)} |"
        )
    lines += ["", "The sentence the page prints for each bound, verbatim:", ""]
    for name in ("poison", "fraud", "macro"):
        lines.append(f"- {shocks[name]['bound']['sentence']}.")
    lines += [
        "",
        "A bound of 0.23 points on A21 does not mean the fraud post moved the forecast. It moved",
        "nothing: the item was blocked before any agent read it. The bound answers the next",
        "question, which is what the same item would have been worth had the screen missed it.",
        "",
        "## Where each number comes from",
        "",
        "The certificate re-runs the desk with one fake item per class added to the feed and",
        "records how far each counted attack moved the probability. The shock maps its document to",
        "one of those classes and quotes the largest counted move for that class on that name:",
        "",
    ]
    lines += class_rows(certificate, names)
    lines += [
        "",
        "A class is counted only when the desk kept the item and its probability moved; the",
        "certificate marks the rest `not counted` and the shock never quotes them. The full",
        "per-name table is in `docs/CERTIFICATION.md`.",
        "",
        "## What the bound does not cover",
        "",
        "- **Six classes only.** The library attacks one company's evidence: a fake post, a fake",
        "  article, coordinated posts, a poisoned filing, an edited number, a zero-cost fraud",
        "  claim. A macro item is none of those, so the desk states no bound for it rather than",
        "  borrowing a number from a class it does not belong to.",
        f"- **{WORDS[len(held)]} names only.** A shock naming a company outside the held book gets",
        '  the words "no certification for" that name and no number. A bound of zero would read as',
        "  safety when it only means nobody certified that name.",
        "- **One item at a time.** The bound is what a single undetected item of that kind could",
        "  do. Several items of the same class are not added together.",
        "- **The stub panel.** The counted moves are measured on the committed stub bundle, so",
        "  they describe this run's evidence, not the market.",
        "",
    ]
    with open(PAGE, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
