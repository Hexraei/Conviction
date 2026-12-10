"""Write outputs/<bundle>/book_walk.json: the paper book walked forward on the calibration's dates.

    PYTHONPATH=. python3 scripts/build_book_walk.py --dataset data/live --out outputs/live

Everything is computed from the committed prices and documents; nothing is typed in.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from conviction.adapter import load_dataset
from conviction.book_walk import walk_book
from conviction.pipeline import _screened_corpus


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="data/live")
    ap.add_argument("--out", default="outputs/live")
    args = ap.parse_args()
    run = json.load(open(os.path.join(args.out, "forecast.json"), encoding="utf-8"))
    adapter = load_dataset(args.dataset)
    corpus = _screened_corpus(adapter.docs())[0]
    doc = walk_book(adapter, corpus, adapter.companies(), run["as_of"], run["horizon_days"])
    doc["index_name"] = run.get("index_name") or "NIFTY 50"
    doc["as_of"] = run["as_of"]
    with open(os.path.join(args.out, "book_walk.json"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    print(json.dumps({k: doc[k] for k in ("windows", "book", "index")}))


if __name__ == "__main__":
    main()
