"""Freeze a live pull into a committed bundle and run the desk on it.

    python3 scripts/freeze_live_bundle.py                       # today's cache, in IST
    python3 scripts/freeze_live_bundle.py --date 2026-12-10
    python3 scripts/freeze_live_bundle.py --cache-dir data/cache/live/2026-12-10

The cache a live run writes is the desk's record of one pull, but it is raw request
payloads and it is git-ignored. This turns that pull into the dataset format the rest of
the repository reads (`data/live/`), runs the desk on it into `outputs/live/`, and prints
what to commit. Dropping those two directories into the repository is what switches the
hosted page from the stub to real NSE names; with either missing the page keeps the stub.

What it does not do: fetch anything. Run `python3 -m conviction run --dataset live` first
(or `inspect`), on a machine the endpoints will answer, and run
`scripts/pull_nse_filings.py` for the filing half of the bundle: that script reads the
filing PDFs, which is the one thing a live run deliberately leaves out.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from conviction import live, pipeline, report  # noqa: E402
from conviction.adapter import Doc  # noqa: E402

BUNDLE = ROOT / "data" / "live"
OUTPUTS = ROOT / "outputs" / "live"


def _doc_record(doc: Doc) -> dict:
    """One document in the shape `adapter` reads back, provenance included."""
    record = {
        "doc_id": doc.doc_id,
        "date": doc.date,
        "company": doc.company,
        "kind": doc.kind,
        "title": doc.title,
        "text": doc.text,
        "source": doc.source,
        "reliability": doc.reliability,
    }
    if doc.url:
        record["url"] = doc.url
    if doc.fetched_at:
        record["fetched_at"] = doc.fetched_at
    return record


def write_bundle(adapter, bundle: Path = BUNDLE) -> dict:
    """Write the pulled data as a dataset bundle. Returns a count of what was written."""
    bundle.mkdir(parents=True, exist_ok=True)
    companies = adapter.companies()
    sectors = adapter.sectors()

    with open(bundle / "prices.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "code", "open", "high", "low", "close", "volume"])
        for code in companies:
            for row in adapter.prices(code):
                writer.writerow(
                    [row.date, code, row.open, row.high, row.low, row.close, row.volume]
                )

    with open(bundle / "index.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["date", "open", "high", "low", "close", "volume"])
        for row in adapter.index():
            writer.writerow([row.date, row.open, row.high, row.low, row.close, row.volume])

    with open(bundle / "companies.json", "w", encoding="utf-8") as fh:
        json.dump(
            [{"code": code, "sector": sectors.get(code, "")} for code in companies],
            fh,
            indent=1,
        )
        fh.write("\n")

    by_kind: dict[str, list[dict]] = {"news": [], "macro": [], "filing": [], "social": []}
    for doc in adapter.docs():
        by_kind.setdefault(doc.kind, []).append(_doc_record(doc))
    counts = {}
    for kind, name in (("filing", "filings"), ("news", "news"), ("social", "social"),
                       ("macro", "macro")):
        records = by_kind.get(kind, [])
        counts[kind] = len(records)
        with open(bundle / f"{name}.jsonl", "w", encoding="utf-8") as fh:
            for record in records:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    meta = adapter.manifest()
    manifest = {
        "name": "live-nse",
        "as_of": meta.get("as_of"),
        "index_code": meta.get("index_code"),
        "companies": companies,
        "note": (
            "a frozen live NSE pull: real tickers, real trading dates, prices from Yahoo "
            "Finance's public chart endpoint and headlines from Google News RSS, both "
            "cached with their URL and fetch time, plus the corporate announcements NSE "
            "publishes (scripts/pull_nse_filings.py). No social feed is connected, so "
            "social.jsonl is empty on purpose."
        ),
        "fetched_at": meta.get("fetched_at"),
        "cache_dir": meta.get("cache_dir"),
        "sources": meta.get("sources", []),
        "terms": meta.get("terms", {}),
        "recording": meta.get("recording"),
    }
    with open(bundle / "manifest.json", "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
        fh.write("\n")
    return {"companies": len(companies), "documents": counts, "bundle": str(bundle)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="freeze a live pull into a committed bundle")
    parser.add_argument("--date", default=None, help="the dated bundle to read, e.g. 2026-12-10")
    parser.add_argument("--cache-dir", default=None, help="one exact cache directory to read")
    parser.add_argument("--cache-root", default=None, help="the root the dated bundles sit under")
    parser.add_argument(
        "--symbols",
        default=None,
        help="comma-separated tickers to freeze, when the cache holds a subset of the universe",
    )
    parser.add_argument("--bundle", default=str(BUNDLE), help="where to write the bundle")
    parser.add_argument("--out", default=str(OUTPUTS), help="where to write the run")
    parser.add_argument(
        "--no-run", action="store_true", help="write the bundle only, do not run the desk"
    )
    args = parser.parse_args(argv)

    if args.date:
        os.environ[live.DATE_ENV] = args.date
    if args.cache_dir:
        os.environ[live.DIR_ENV] = args.cache_dir

    symbols = [s.strip().upper() for s in args.symbols.split(",")] if args.symbols else None
    adapter = live.LiveAdapter(cache_root=args.cache_root, symbols=symbols)
    adapter.validate()
    written = write_bundle(adapter, Path(args.bundle))
    print(f"bundle: {written['bundle']}")
    print(f"  {written['companies']} companies, documents: {written['documents']}")
    print(f"  read from {adapter._dir}")

    if args.no_run:
        return 0
    outputs = pipeline.run(args.bundle, args.out, use_model=False)
    report.write(outputs, args.out)
    print(f"run: {args.out}")
    print(f"  {len(outputs['forecasts'])} forecasts, "
          f"{outputs['citations']['counts']['verified']} claims verified, "
          f"{outputs['citations']['counts']['blocked']} blocked")
    print("\ncommit both halves together:")
    print(f"  git add {os.path.relpath(args.bundle, ROOT)} {os.path.relpath(args.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
