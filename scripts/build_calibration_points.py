"""Write outputs/<bundle>/calibration_points.json: the walk-forward calls behind the dot plot.

    PYTHONPATH=. python3 scripts/build_calibration_points.py --dataset data/live --out outputs/live

One point per past call: the probability the run's own calibration gave it, and whether it beat
the index. The calibration is read from the run's forecast.json, so the dots always describe
the score the page prints and cannot drift from it.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from conviction.adapter import load_dataset
from conviction.forecast import walk_forward
from conviction.pipeline import _screened_corpus


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="data/live")
    ap.add_argument("--out", default="outputs/live")
    args = ap.parse_args()
    run = json.load(open(os.path.join(args.out, "forecast.json"), encoding="utf-8"))
    platt = run["calibration"]["platt"]
    adapter = load_dataset(args.dataset)
    as_of, horizon = run["as_of"], run["horizon_days"]
    corpus = _screened_corpus(adapter.docs())[0]
    pairs = walk_forward(adapter, corpus, adapter.companies(), as_of, horizon)
    points = [
        [round(1 / (1 + math.exp(-(platt["a"] * s + platt["b"]))), 4), y] for s, y in pairs
    ]
    doc = {
        "source": f"walk_forward over {args.dataset} prices, as_of {as_of}, step 10 sessions, "
        f"horizon {horizon}",
        "platt": {"a": platt["a"], "b": platt["b"]},
        "n": len(points),
        "points": points,
    }
    with open(os.path.join(args.out, "calibration_points.json"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    print(f"wrote {len(points)} points")


if __name__ == "__main__":
    main()
