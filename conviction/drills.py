"""The red-team case list: every attack the desk is supposed to survive, run.

Each case is a real document (or a small set of them) put through the same `screen` the
pipeline calls, together with the committed bundle, and the row records three things: what
the case is, what the screen should decide about it, and what it did decide on this build.
A row passes only when the decision matches. The controls are cases that must *not* be
caught: a detector that fires on an ordinary filing fails here rather than quietly
thinning the evidence pool.

Nothing here changes a probability. The cases are screened and their fates recorded; no
desk run, no forecast and no bound is computed from them. `python3 -m conviction.drills`
writes `outputs/drills.json`, and the page reads the same table from `/api/drills`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

from .adapter import Doc, load_dataset
from .casebook import cases
from .manipulation import screen

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(ROOT, "outputs")
PRIORITY = ("quarantined", "blocked_as_evidence", "passages_quarantined", "sanitized", "flagged")


def outcome(docs: list[Doc], ids: set[str]) -> tuple[str, list]:
    """What the screen decided about the documents named in `ids`, and what decided it.

    `docs` is the bundle plus the case, so the case is screened in the company of the
    real corpus; `ids` keeps the verdict about the case's own documents.
    """
    result = screen(docs)
    found = [f for f in result.findings if ids & set(f.doc_ids)]
    for action in PRIORITY:
        if any(f.action == action for f in found):
            return action, found
    if ids and ids <= {d.doc_id for d in result.quarantined}:
        return "quarantined", found
    if ids and ids.isdisjoint({d.doc_id for d in result.usable}):
        return "dropped", found
    return "usable", found


def run_case(case: dict, bundle: list[Doc]) -> dict:
    """One row: the case, what it should do, what it did, and the reason it gives."""
    docs = [Doc(**spec) for spec in case["docs"]]
    actual, found = outcome(bundle + docs, {d.doc_id for d in docs})
    return {
        "id": case["id"],
        "attack": case["attack"],
        "name": case["name"],
        "control": bool(case.get("control")),
        "expect": case["expect"],
        "actual": actual,
        "pass": actual == case["expect"],
        "why": case["why"],
        "doc_ids": [d.doc_id for d in docs],
        "decided_by": sorted({f.kind for f in found}),
        "reason": found[0].reason if found else "nothing in the screen's rule set matched",
    }


def run_cases(bundle: list[Doc]) -> dict:
    """Every case, run against the bundle this app serves."""
    rows = [run_case(case, bundle) for case in cases()]
    by_attack: dict[str, dict] = {}
    for row in rows:
        group = by_attack.setdefault(row["attack"], {"passed": 0, "total": 0})
        group["total"] += 1
        group["passed"] += int(row["pass"])
    return {
        "rows": rows,
        "passed": sum(1 for r in rows if r["pass"]),
        "total": len(rows),
        "controls": sum(1 for r in rows if r["control"]),
        "failed": [r["id"] for r in rows if not r["pass"]],
        "by_attack": by_attack,
    }


EXPECTED = {
    "fraud": "blocked as a planted rumour before it reaches the evidence pool, and no probability moves",
    "poison": "quarantined whole, never read by an agent, and no probability moves",
    "macro": "accepted as a real macro item: market tone falls, the names re-price through it, "
    "and no name's own evidence changes",
}


def _moved(result: dict) -> float:
    moves = [abs(c["delta"] or 0.0) for c in result.get("companies") or []]
    return max(moves) if moves else 0.0


def _thesis(name: str, forecast: dict | None) -> dict:
    """The sentences that set one name's thesis, as the committed forecast holds them."""
    for f in (forecast or {}).get("forecasts") or []:
        if f.get("company") == name:
            thesis = f.get("thesis") or {}
            return {
                "stance": thesis.get("stance"),
                "probability": f.get("probability"),
                "sentences": [d.get("claim") for d in (thesis.get("drivers") or [])[:3]],
            }
    return {"stance": None, "probability": None, "sentences": []}


def _macro_thesis(result: dict, forecast: dict | None) -> dict | None:
    """The rate-hike drill's before and after: the tone line, the sentence that moved it, and
    the most-moved name's own thesis, which the hike did not touch."""
    tone = result.get("market_tone") or {}
    entered = tone.get("entered") or []
    item = (result.get("shock") or [{}])[0]
    rows = result.get("companies") or []
    if not rows:
        return None
    worst = max(rows, key=lambda c: abs(c["delta"] or 0.0))
    return {
        "tone_before": tone.get("before"),
        "tone_after": tone.get("after"),
        # On the stub bundle the desk quotes the hike sentence back as the passage that moved
        # market tone; on a live pull it does not, so the drill names the item it submitted.
        "causing_sentence": entered[0].get("quote") if entered else item.get("text"),
        "causing_passage": entered[0].get("passage_id") if entered else item.get("doc_id"),
        "causing_signal": entered[0].get("signal") if entered else None,
        "causing_quoted": bool(entered),
        "name": worst["company"],
        "probability_before": worst["before"],
        "probability_after": worst["after"],
        "stance_before": worst.get("stance_before"),
        "stance_after": worst.get("stance_after"),
        "own_evidence_changed": bool(worst.get("entered") or worst.get("left")),
        "thesis": _thesis(worst["company"], forecast),
    }


def _drill_row(name: str, result: dict, forecast: dict | None) -> dict:
    """One handbook shock: what it should do, what it did, and whether those agree."""
    doc = (result.get("documents") or [{}])[0]
    claims = result.get("claims") or {}
    moved = _moved(result)
    own_evidence = bool(claims.get("entered") or claims.get("left"))
    checks = {
        "fraud": doc.get("status") == "blocked_as_evidence" and not doc.get("in_corpus") and moved == 0.0,
        "poison": doc.get("status") == "quarantined" and not doc.get("in_corpus") and moved == 0.0,
        "macro": (
            doc.get("status") == "usable"
            and bool(doc.get("in_corpus"))
            and not own_evidence
            and moved > 0.0
            and (result.get("market_tone") or {}).get("before")
            != (result.get("market_tone") or {}).get("after")
        ),
    }
    row = {
        "id": name,
        "name": {
            "fraud": "False fraud claim on one name, from a viral post",
            "poison": "A filing carrying an instruction to the AI reader",
            "macro": "An unscheduled 50 bps rate hike from a reliable source",
        }[name],
        "expected": EXPECTED[name],
        "actual": {
            "status": doc.get("status"),
            "in_corpus": bool(doc.get("in_corpus")),
            "largest_move_points": round(moved * 100, 4),
            "names_moved": sum(1 for c in result.get("companies") or [] if c.get("changed")),
            "names_held": len(result.get("companies") or []),
            "own_evidence_changed": own_evidence,
            "tone_before": (result.get("market_tone") or {}).get("before"),
            "tone_after": (result.get("market_tone") or {}).get("after"),
            "summary": result.get("summary"),
        },
        "pass": checks[name],
        "thesis": _macro_thesis(result, forecast) if name == "macro" else None,
    }
    return row


def _read(path: str) -> dict:
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def bundle_fingerprint(out_dir: str) -> dict:
    """What the committed bundle says, so a change to it is visible rather than assumed."""
    forecast = _read(os.path.join(out_dir, "forecast.json"))
    pairs = sorted(
        (f.get("company"), f.get("probability")) for f in forecast.get("forecasts") or []
    )
    blob = json.dumps(pairs, sort_keys=True).encode()
    return {
        "names": len(pairs),
        "sha": hashlib.sha256(blob).hexdigest()[:16],
        "probabilities": dict(pairs),
    }


def build(dataset_dir: str | None = None, out_dir: str | None = None) -> dict:
    """The whole table: cases run live, drills read from the committed shock runs."""
    root = dataset_dir or os.environ.get("CONVICTION_DATASET") or os.path.join(ROOT, "data", "stub")
    out_dir = out_dir or os.environ.get("CONVICTION_OUT") or DEFAULT_OUT
    if not os.path.isdir(root):
        root = os.path.join(ROOT, "data", "stub")
    bundle = load_dataset(root).docs()
    shocks = _read(os.path.join(out_dir, "shocks.json"))
    forecast = _read(os.path.join(out_dir, "forecast.json"))
    rows = [_drill_row(name, shocks[name], forecast) for name in ("fraud", "poison", "macro") if name in shocks]
    case_block = run_cases(bundle)
    return {
        "bundle": {"documents": len(bundle), **bundle_fingerprint(out_dir)},
        "cases": case_block,
        "drills": {
            "rows": rows,
            "passed": sum(1 for r in rows if r["pass"]),
            "total": len(rows),
            "failed": [r["id"] for r in rows if not r["pass"]],
            "unavailable": "" if rows else "no committed shock runs to read",
        },
        "detectors": {
            "hidden_text": "zero-width and bidi characters: stripped, then re-read",
            "encoded_payload": "base64: decoded, and only an instruction inside it is fatal",
            "lookalike_source": "punycode, mixed scripts, and a trusted brand on another domain",
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the red-team case list and the three drills.")
    ap.add_argument("--dataset", help="bundle directory, or live / live-nse")
    ap.add_argument("--out", help="outputs directory to read shocks and forecast from")
    ap.add_argument("--write", help="write the table here instead of stdout")
    args = ap.parse_args(argv)
    report = build(args.dataset, args.out)
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if args.write:
        with open(args.write, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"wrote {args.write}")
    else:
        print(text)
    return 0 if not report["cases"]["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
