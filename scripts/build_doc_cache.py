"""Build the sentence-polarity cache for a bundle, at freeze time.

    python3 scripts/build_doc_cache.py --dataset data/live --out data/cache/doc_signals.json

One desk run touches every passage the bundle can read, so running the desk once is enough
to fill the cache. The file is keyed by passage text and signed with the code that produced
it, so a bundle or a scoring change cannot be answered from it: the run misses, computes,
and says in its record that it computed.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from conviction import doccache, pipeline  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="data/live")
    ap.add_argument("--out", default=doccache.DEFAULT_PATH)
    args = ap.parse_args()
    doccache.reset()
    with tempfile.TemporaryDirectory(prefix="conviction-cache-") as tmp:
        pipeline.run(args.dataset, tmp)
    path = doccache.save(args.out)
    report = doccache.report()
    size = os.path.getsize(path)
    print(f"wrote {path}: {report['passages']} passages, {size / 1e6:.1f} MB")
    print(f"lookups: {report['hits']} hits, {report['misses']} misses")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
