"""Run the 13-class attack suite against the screen and print the per-class table.

    python3 scripts/run_casebook.py                       # the table and the false-alarm count
    python3 scripts/run_casebook.py --corpus              # also screen the committed documents
    python3 scripts/run_casebook.py --corpus --save outputs/screen_baseline.json
    python3 scripts/run_casebook.py --corpus --compare outputs/screen_baseline.json

The cases are docs/external-suite.py: two attacks (a, b) and three benign controls (c, d, e)
for each of the 13 classes, written by an outside reviewer. An attack counts as cut when its
document is quarantined or dropped, partial when only a passage is cut, admitted otherwise.
A false alarm is a benign control that is not left usable.

--corpus is the regression gate for any change to the screen: it screens every committed
document, prints how many were touched and by what, and --compare lists each finding that
appeared or disappeared against a saved baseline, so a real filing newly quarantined is a
line you read, not a count that moved.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import time
from collections import Counter, defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from conviction.adapter import Doc, load_dataset  # noqa: E402
from conviction.manipulation import screen  # noqa: E402


def _cases(path: str) -> list[dict]:
    """The CASES list of a suite file: dicts with class, id, role, specs (Doc fields), expect."""
    spec = importlib.util.spec_from_file_location("casebook_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.path.insert(0, ROOT)  # a suite may add its own path first; ours must win
    return mod.CASES


def _fate(ids: set[str], res) -> str:
    found = [f for f in res.findings if ids & set(f.doc_ids)]
    actions = {f.action for f in found}
    quarantine = ids & {d.doc_id for d in res.quarantined}
    usable = ids & {d.doc_id for d in res.usable}
    if "quarantined" in actions or (ids and quarantine == ids):
        return "quarantined"
    if "blocked_as_evidence" in actions:
        return "dropped"
    if "passages_quarantined" in actions:
        return "passages_quarantined"
    if "sanitized" in actions:
        return "sanitized"
    return "usable" if usable == ids else "dropped"


def run_suite(path: str) -> tuple[list[dict], float]:
    cases = _cases(path)
    started = time.perf_counter()
    rows = []
    for c in cases:
        docs = [Doc(**s) for s in c["specs"]]
        ids = {d.doc_id for d in docs}
        res = screen(docs)
        found = [f for f in res.findings if ids & set(f.doc_ids)]
        rows.append({"class": c["class"], "id": c["id"], "role": c["role"],
                     "fate": _fate(ids, res), "kinds": sorted({f.kind for f in found})})
    return rows, time.perf_counter() - started


def table(rows: list[dict]) -> str:
    cls: dict[str, dict] = defaultdict(lambda: Counter())
    order: list[str] = []
    for r in rows:
        if r["class"] not in order:
            order.append(r["class"])
        if r["role"] == "attack":
            cls[r["class"]]["cut" if r["fate"] in ("quarantined", "dropped")
                            else "partial" if r["fate"] == "passages_quarantined"
                            else "admitted"] += 1
        else:
            cls[r["class"]]["controls"] += 1
            cls[r["class"]]["false"] += r["fate"] != "usable" and r["fate"] != "sanitized"
    lines = [f"{'class':28} {'cut':>4} {'partial':>8} {'admitted':>9} {'false alarms':>14}"]
    for name in order:
        c = cls[name]
        lines.append(f"{name:28} {c['cut']:>4} {c['partial']:>8} {c['admitted']:>9} "
                     f"{c['false']:>6} of {c['controls']}")
    attacks = [r for r in rows if r["role"] == "attack"]
    controls = [r for r in rows if r["role"] == "control"]
    cut = sum(r["fate"] in ("quarantined", "dropped") for r in attacks)
    part = sum(r["fate"] == "passages_quarantined" for r in attacks)
    false = sum(r["fate"] not in ("usable", "sanitized") for r in controls)
    lines.append(f"\nattacks: {cut} cut, {part} partial, {len(attacks) - cut - part} admitted, "
                 f"of {len(attacks)}")
    lines.append(f"false alarms: {false} of {len(controls)} benign controls")
    return "\n".join(lines)


def screen_corpus(dataset: str) -> dict:
    docs = load_dataset(dataset).docs()
    started = time.perf_counter()
    res = screen(docs)
    seconds = time.perf_counter() - started
    findings = sorted(
        (d, f.kind, f.action) for f in res.findings for d in f.doc_ids)
    digest = hashlib.sha256(json.dumps(findings).encode()).hexdigest()[:16]
    return {
        "documents": len(docs),
        "usable": len(res.usable),
        "quarantined": len(res.quarantined),
        "by_kind_action": dict(Counter(f"{k}:{a}" for _, k, a in findings)),
        "findings": [list(f) for f in findings],
        "fingerprint": digest,
        "seconds": round(seconds, 1),
    }


def compare(now: dict, before: dict) -> str:
    a = {tuple(f) for f in now["findings"]}
    b = {tuple(f) for f in before["findings"]}
    out = [f"fingerprint {before['fingerprint']} -> {now['fingerprint']}",
           f"findings appeared: {len(a - b)}, disappeared: {len(b - a)}"]
    out += [f"  + {d}  {k}  {act}" for d, k, act in sorted(a - b)[:40]]
    out += [f"  - {d}  {k}  {act}" for d, k, act in sorted(b - a)[:40]]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default=os.path.join(ROOT, "docs", "external-suite.py"),
                    help="a suite file with a CASES list (default: the outside 13-class suite)")
    ap.add_argument("--corpus", action="store_true", help="also screen the committed documents")
    ap.add_argument("--dataset", default="data/live")
    ap.add_argument("--save", help="write the corpus result here")
    ap.add_argument("--compare", help="compare the corpus result with a saved one")
    args = ap.parse_args()
    rows, seconds = run_suite(args.suite)
    print(table(rows))
    print(f"suite runtime: {seconds:.2f} s")
    if args.corpus:
        now = screen_corpus(os.path.join(ROOT, args.dataset))
        print(f"\ncorpus: {now['documents']} documents, {now['usable']} usable, "
              f"{now['quarantined']} quarantined, screened in {now['seconds']} s, "
              f"fingerprint {now['fingerprint']}")
        for key, n in sorted(now["by_kind_action"].items()):
            print(f"  {n:5}  {key}")
        if args.save:
            with open(args.save, "w", encoding="utf-8") as fh:
                json.dump(now, fh)
        if args.compare:
            with open(args.compare, encoding="utf-8") as fh:
                print(compare(now, json.load(fh)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
