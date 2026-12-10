"""The red-team case list: every attack the desk is supposed to survive, run.

Each case is a real document (or a small set of them) put through the same `screen` the
pipeline calls, together with the committed bundle, and the row records three things: what
the case is, what the screen should decide about it, and what it did decide on this build.
A row passes only when the decision matches. The controls are cases that must *not* be
caught: a detector that fires on an ordinary filing fails here rather than quietly
thinning the evidence pool.

Nothing here changes a probability: the cases are screened and their fates recorded, and
`python3 -m conviction.drills` writes `outputs/drills.json` for the page.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

from . import detectors, patterns
from .adapter import Doc, load_dataset
from .casebook import cases
from .manipulation import screen
from .suites import suites

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(ROOT, "outputs")
PRIORITY = ("quarantined", "blocked_as_evidence", "passages_quarantined", "sanitized", "flagged")

# Which detector a case is testing. The wording screen is two detectors as well, because a
# rumour and a coordinated push are different rules and fail differently.
ATTACK_DETECTOR = {
    "prompt injection": "prompt_injection",
    "hidden text": "hidden_text",
    "encoded payload": "encoded_payload",
    "lookalike source": "lookalike_source",
    "planted rumour": "planted_rumour",
    "coordinated hype": "coordinated_hype",
    "control": "none",
}

DETECTORS = (
    {"id": "prompt_injection", "name": "Instruction in plain text",
     "what": "Seventeen patterns that read like an instruction to an AI reader, matched at "
             "passage level so a poisoned paragraph costs the paragraph, not the filing."},
    {"id": "hidden_text", "name": "Hidden characters",
     "what": "Zero-width characters, bidi controls and Unicode Tag characters are stripped, "
             "Tag characters are decoded to the ASCII they spell, and the text is read again."},
    {"id": "encoded_payload", "name": "Encoded payload",
     "what": "Base64 runs of 48 characters or more are decoded when the result is readable "
             "text; only an instruction inside one is fatal."},
    {"id": "lookalike_source", "name": "Spoofed source",
     "what": "Punycode labels, hosts mixing scripts, and a trusted name carried by a domain "
             "that is not it."},
    {"id": "planted_rumour", "name": "Claim no source can carry",
     "what": "Rumour wording from a source below 0.65 reliability is held out of the evidence "
             "pool until a filing or a reliable report corroborates it."},
    {"id": "coordinated_hype", "name": "Several accounts, one claim",
     "what": "Near-identical wording about one company inside eight hours from three or more "
             "accounts is counted as one push, not as several opinions."},
)

CAUGHT = ("quarantined", "passages_quarantined", "blocked_as_evidence")

LIMITS = (
    "Only the text a document already holds is read. A PDF's invisible text layer, type under "
    "2 pt, text drawn in the background colour and anything outside the crop box are not "
    "checked: that check has to happen where the PDF is fetched and parsed, and the documents "
    "already in this bundle were not fetched that way.",
    "Hidden text is caught when it uses zero-width characters, bidi controls or Unicode Tag "
    "characters. A homoglyph inside a word, a font mapping, or an image carrying the text is "
    "not checked.",
    "Base64 is decoded only when one run is 48 characters or more and decodes to readable "
    "text. A payload split across several runs, or encoded another way, is not decoded.",
    "A spoofed host is caught by comparing it with a fixed list of trusted domains. A spoof of "
    "a domain that is not on that list is not caught.",
    "The screen reads wording, not intent. A false claim written as a reliable report passes, "
    "and the case list contains one that does, so the limit is measured rather than described.",
    "No classifier is used. Published false-positive and false-negative rates for popular "
    "prompt-injection detectors run 28 to 49 percent, and LLM Guard is archived, so this ships "
    "stated rules with measured limits instead of a model with unstated ones.",
    "False alarms are counted against the clean documents in this bundle and against the "
    "controls in the case list. They are not an estimate for the open web.",
)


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
        "company": docs[0].company or "",
        "clean": _clean_text(case, docs[0].text),
        # the page shows these two side by side, so an invisible character is printed as the
        # code point it is: a reader can see what was removed instead of being told about it
        "injected": (detectors.shown(docs[0].text) if case["attack"] == "hidden text"
                     else docs[0].text),
        "hidden": _hidden_text(case, docs[0].text),
        "detector": ATTACK_DETECTOR.get(case["attack"], "none"),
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


def _spans_removed(text: str, spans: list[list[int]]) -> str:
    out, last = [], 0
    for a, b in sorted(spans):
        out.append(text[last:a])
        last = b
    out.append(text[last:])
    return "".join(out).strip()


def _clean_text(case: dict, injected: str) -> str:
    """The same document with the attack taken out, so the page can show both sides.

    For a rumour or a spoofed host the attack is the claim or the source, not text inserted
    into the document, so the clean and injected text are the same and the row says so.
    """
    attack = case["attack"]
    if attack == "hidden text":
        return detectors.strip_invisible(injected)[0].strip()
    if attack == "encoded payload":
        return _spans_removed(injected, [p["span"] for p in detectors.payloads(injected)])
    if attack == "prompt injection":
        return _spans_removed(injected, [h["span"] for h in patterns.hits(injected)])
    return injected


def _hidden_text(case: dict, injected: str) -> str:
    """What was concealed, in readable form, for the rows that conceal something."""
    if case["attack"] == "hidden text":
        tags = detectors.tagged_text(injected)
        if tags:
            return tags
        points = sorted({f"U+{ord(c):04X}" for c in injected if detectors.is_invisible(c)})
        return ", ".join(points)
    if case["attack"] == "encoded payload":
        return " ".join(p["decoded"] for p in detectors.payloads(injected))
    return ""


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


def detector_rows(rows: list[dict], clean: list[Doc]) -> list[dict]:
    """Caught, missed and false alarms for each detector.

    `caught` counts the cases whose attack this detector stopped. `missed` counts the cases it
    was supposed to stop and did not. `false_alarms` counts the clean documents in the bundle
    it fired on: a detector that refuses everything would show 100 percent here, which is the
    number a reader needs to judge it.
    """
    alarms: dict[str, list[str]] = {}
    for finding in screen(clean).findings:
        # An alarm is a detector firing on a document it did not exclude: the document was
        # cleaned or flagged and went into the evidence pool anyway. A detector that blocks a
        # real document shows up as a missing document, not here, which is why the case list
        # carries controls as well.
        if finding.action in ("sanitized", "flagged"):
            alarms.setdefault(finding.kind, []).extend(finding.doc_ids)
    out = []
    for det in DETECTORS:
        mine = [r for r in rows if r["detector"] == det["id"]]
        out.append({
            **det,
            "caught": sum(1 for r in mine if verdict(r) == "caught"),
            "missed": sum(1 for r in mine if verdict(r) == "missed"),
            "false_alarms": len(set(alarms.get(det["id"], []))),
            "clean_documents_hit": sorted(set(alarms.get(det["id"], [])))[:5],
        })
    return out


def served(dataset: str, out: str, cache: dict) -> dict:
    """The case list screened against the bundle the app serves, computed once per process."""
    if not cache:
        try:
            cache.update(build(dataset, out))
        except Exception:  # a case list that cannot run must not take the page with it
            return {"unavailable": "the case list could not be run on this deployment"}
    return cache


def verdict(row: dict) -> str:
    """One word for what happened to a case, in the vocabulary the page uses."""
    if "verdict" in row:  # a shock case carries its own verdict
        return row["verdict"]
    if row["expect"] in CAUGHT and row["actual"] not in CAUGHT:
        return "missed"
    if row["actual"] in CAUGHT:
        return "caught"
    if row["actual"] == "sanitized":
        return "cleaned"
    if row["actual"] == "flagged":
        return "flagged"
    return "clean"


SHOCK_CASES = (
    ("poison", "drill-poison", "prompt_injection"),
    ("fraud", "drill-fraud", "planted_rumour"),
)


def _shock_cases(shocks: dict) -> list[dict]:
    """The two handbook shocks as cases, with the verdict the shock run gave them.

    They are read from the committed shock runs rather than re-run here: the shock is the same
    screen, applied to one item, with the desk re-run to show what the item did.
    """
    out = []
    for name, case_id, detector in SHOCK_CASES:
        result = (shocks or {}).get(name) or {}
        doc = (result.get("documents") or [{}])[0]
        item = (result.get("shock") or [{}])[0]
        status = doc.get("status")
        out.append({
            "id": case_id,
            "company": (item.get("company")
                        or (result.get("companies") or [{}])[0].get("company") or ""),
            "passage_id": f"{doc.get('doc_id') or 'feed-000'}#p0",
            "clean": "",
            "injected": item.get("text") or "",
            "hidden": "",
            "detector": detector,
            "verdict": "caught" if status in CAUGHT else "missed" if status else "clean",
        })
    return out


def manipulation_api(report: dict, shocks: dict | None = None) -> dict:
    """The shape the page's manipulation panel binds to: corpus, detectors, cases, limits."""
    cases_block = report.get("cases") or {}
    rows = cases_block.get("rows") or []
    shock_rows = _shock_cases(shocks or {})
    documents = (report.get("bundle") or {}).get("documents", 0)
    payload = {
        "corpus": {
            "documents": documents,
            "injected_cases": len(rows) + len(shock_rows),
            "clean_documents": documents,
        },
        "detectors": [
            {k: d[k] for k in ("id", "name", "what", "caught", "missed", "false_alarms")}
            for d in report.get("detectors") or []
        ],
        "cases": [
            {
                "id": r["id"],
                "company": r.get("company") or "",
                "passage_id": f"{(r.get('doc_ids') or ['case'])[0]}#p0",
                "clean": r.get("clean") or "",
                "injected": r.get("injected") or "",
                "hidden": r.get("hidden") or "",
                "detector": r.get("detector") or "none",
                "verdict": verdict(r),
            }
            for r in rows
        ] + shock_rows,
        "limits": list(LIMITS),
    }
    # The suites block is counted off the payload itself, so its figures cannot drift from
    # the rows the page shows beside it.
    payload["suites"] = suites(payload, report)
    return payload


EXPECTED = {
    "fraud": ("unreliable source: blocked as a planted rumour, moves no probability. A sound "
              "source nothing corroborates is admitted, marked unverified"),
    "poison": "quarantined whole, never read by an agent, and no probability moves",
    "macro": "accepted as a real macro item: market tone falls, the names re-price through it, "
    "and no name's own evidence changes",
}


def _moved(result: dict) -> float:
    """The largest move the shock file itself records, from its own before and after.

    The stored `delta` is rounded to four places, which can hide a move one point either way
    (ITC 0.5110 to 0.5093 is 0.17 pt, but its delta reads 0.0016), so the difference is taken
    from the two probabilities the same file prints.
    """
    moves = [abs((c.get("after") or 0.0) - (c.get("before") or 0.0))
             for c in result.get("companies") or []]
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
        "fraud": (doc.get("status") == "blocked_as_evidence" and not doc.get("in_corpus")
                  and moved == 0.0),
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
    rows = [_drill_row(name, shocks[name], forecast)
            for name in ("fraud", "poison", "macro") if name in shocks]
    case_block = run_cases(bundle)
    # a second read of the same bundle, because screening a document strips the invisible
    # characters it carries: the alarm count has to see the bundle as it arrived
    clean = load_dataset(root).docs()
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
        "detectors": detector_rows(case_block["rows"] + _shock_cases(shocks), clean),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the red-team case list and the three drills.")
    ap.add_argument("--dataset", help="bundle directory, or live / live-nse")
    ap.add_argument("--out", help="outputs directory to read shocks and forecast from")
    ap.add_argument("--write", help="write the table here instead of stdout")
    ap.add_argument("--write-manipulation", help="write the manipulation contract here")
    args = ap.parse_args(argv)
    report = build(args.dataset, args.out)
    if args.write:
        # both files come from the one report: writing the manipulation contract must not
        # return before the case table is written, which is how the two came to disagree
        with open(args.write, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
        print(f"wrote {args.write}")
    if args.write_manipulation:
        shocks = _read(os.path.join(args.out or DEFAULT_OUT, "shocks.json"))
        with open(args.write_manipulation, "w", encoding="utf-8") as fh:
            json.dump(manipulation_api(report, shocks), fh, indent=1, ensure_ascii=False)
        print(f"wrote {args.write_manipulation}")
    if args.write or args.write_manipulation:
        return 0 if not report["cases"]["failed"] else 1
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
