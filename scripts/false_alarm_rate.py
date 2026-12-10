"""Measure the manipulation screen's false-alarm rate on real, benign NSE announcements.

    python3 scripts/false_alarm_rate.py

Input: 200 filings drawn at random (fixed seed, drawn once) from the committed NSE pull
`data/live/filings.jsonl`. Every one is a real exchange announcement with its own URL. Nothing
is written by us and no attack is mixed in. The screen is `manipulation.screen`, called the
way `pipeline.py` calls it, with the committed thresholds. Nothing is tuned here.
"""
from __future__ import annotations

import json
import os
import random
import subprocess
import sys
from collections import Counter
from datetime import date

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from conviction.adapter import load_dataset  # noqa: E402
from conviction.manipulation import screen  # noqa: E402

N = 200
SEED = 20261210  # the day of the pull; drawn once, never re-rolled


def main() -> None:
    docs = load_dataset(os.path.join(ROOT, "data", "live")).docs()
    filings = [d for d in docs if d.kind == "filing" and d.url]
    filings.sort(key=lambda d: d.doc_id)
    sample = sorted(random.Random(SEED).sample(filings, N), key=lambda d: d.doc_id)

    inputs = [{"doc_id": d.doc_id, "company": d.company, "date": d.date, "title": d.title,
               "source": d.source, "source_url": d.url, "fetched_at": d.fetched_at,
               "characters": len(d.text)} for d in sample]
    with open(os.path.join(ROOT, "data", "false-alarm-input.json"), "w", encoding="utf-8") as fh:
        json.dump({"description": "200 real NSE corporate announcements drawn at random from "
                   "data/live/filings.jsonl with a fixed seed. No synthetic text, no attacks.",
                   "seed": SEED, "pool": len(filings), "documents": inputs},
                  fh, ensure_ascii=False, indent=2)

    result = screen(sample)  # exactly the call pipeline.py makes
    by_doc: dict[str, list] = {}
    for f in result.findings:
        for doc_id in f.doc_ids:
            by_doc.setdefault(doc_id, []).append(f)
    quarantined = {d.doc_id for d in result.quarantined}
    meta = {d.doc_id: d for d in sample}
    flagged = []
    for doc_id in sorted(by_doc):
        d = meta[doc_id]
        flagged.append({
            "doc_id": doc_id, "company": d.company, "date": d.date, "title": d.title,
            "source_url": d.url, "document_quarantined_whole": doc_id in quarantined,
            "findings": [{"kind": f.kind, "action": f.action, "reason": f.reason,
                          "evidence": f.evidence} for f in by_doc[doc_id]],
        })
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip()
    out = {"date": date.today().isoformat(), "commit": commit, "documents_screened": N,
           "flagged": len(flagged), "not_flagged": N - len(flagged),
           "by_kind_action": dict(Counter(f"{x['kind']}:{x['action']}" for r in flagged
                                          for x in r["findings"])),
           "flagged_items": flagged}
    with open(os.path.join(ROOT, "data", "false-alarm-rate.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2, default=str)
    print(f"flagged {len(flagged)} of {N}")


if __name__ == "__main__":
    main()
