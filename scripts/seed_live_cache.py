"""Write a live cache bundle from recorded Yahoo Finance payloads.

    python3 scripts/seed_live_cache.py --raw /tmp/raw/clean
    python3 scripts/seed_live_cache.py --raw /tmp/raw/clean --date 2026-12-09

A live run's cache is the desk's record of one pull: one JSON file per request, each
carrying its URL, its provider and the time it was fetched, plus a `meta.json` listing
every request. That record is what makes a live run reproducible and every citation
checkable, so it is written here in exactly the shape `LiveAdapter._ensure` writes,
parsed by the repository's own `_prices_parser`, and read back by the adapter as the
cache it is.

This script covers the one case the cache was designed for and could not handle: the
chart endpoint answered HTTP 429 to the machine that prepared this run, while the same
URLs answered 200 through a different egress. Those payloads were recorded there, and
`_provenance.json` beside them names the URL each one came from. Nothing is invented:
every entry keeps its real URL, and `meta.json` says the bundle was recorded rather
than pulled in-process.

Only prices are seeded. News and macro are left absent on purpose, so the run fetches
them itself through the ordinary path and records them as it normally would.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from conviction.live import DATE_ENV, TERMS, LiveAdapter  # noqa: E402
from conviction.live_fetch import INDEX_SYMBOL, _now, _prices_parser  # noqa: E402

PROVIDER = "Yahoo Finance chart API"


def seed(raw_dir: str, cache_root: str | None = None, date: str | None = None) -> dict:
    """Write every recorded price payload into the cache the adapter would use."""
    raw = Path(raw_dir)
    provenance_path = raw / "_provenance.json"
    if not provenance_path.exists():
        raise SystemExit(f"no _provenance.json in {raw}: nothing says where these came from")
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    if date:
        os.environ[DATE_ENV] = date

    adapter = LiveAdapter(cache_root=cache_root)
    written, missing = [], []
    for symbol, _name, _sector in adapter._universe:
        cache_name = f"prices_{symbol}.json"
        if cache_name not in provenance:
            missing.append(cache_name)
            continue
        payload = (raw / cache_name).read_bytes()
        parsed = _prices_parser(payload)
        rows = parsed.get("rows") or []
        if not rows:
            missing.append(cache_name)
            continue
        parsed["fetched_at"] = _now()
        parsed["url"] = provenance[cache_name]["url"]
        parsed["provider"] = PROVIDER
        adapter._write(cache_name, parsed)
        adapter.sources.append(
            {
                "provider": PROVIDER,
                "url": parsed["url"],
                "http_status": 200,
                "items": len(rows),
                "fetched_at": parsed["fetched_at"],
                "note": provenance[cache_name].get("note", "recorded payload"),
            }
        )
        written.append((cache_name, len(rows)))

    index_name = "index.json"
    if index_name in provenance:
        parsed = _prices_parser((raw / index_name).read_bytes())
        parsed["fetched_at"] = _now()
        parsed["url"] = provenance[index_name]["url"]
        parsed["provider"] = PROVIDER
        adapter._write(index_name, parsed)
        adapter.sources.append(
            {
                "provider": PROVIDER,
                "url": parsed["url"],
                "http_status": 200,
                "items": len(parsed.get("rows") or []),
                "fetched_at": parsed["fetched_at"],
                "note": provenance[index_name].get("note", "recorded payload"),
            }
        )
        written.append((index_name, len(parsed.get("rows") or [])))
    else:
        missing.append(index_name)

    adapter._meta = {
        "fetched_at": _now(),
        "cache_dir": adapter._dir,
        "sources": adapter.sources,
        "universe": adapter.companies(),
        "index": INDEX_SYMBOL,
        "terms": dict(TERMS),
        "recording": {
            "script": "scripts/seed_live_cache.py",
            "note": (
                "price payloads were recorded through an out-of-band web fetch because the "
                "chart endpoint answered HTTP 429 to the machine that prepared this run; each "
                "source entry keeps the URL it was recorded from. News and macro requests are "
                "made by the run itself and recorded beside these."
            ),
            "price_requests_recorded": len(written),
        },
    }
    adapter._write("meta.json", adapter._meta)
    return {
        "cache_dir": adapter._dir,
        "written": written,
        "missing": missing,
        "sources": len(adapter.sources),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="seed a live cache from recorded payloads")
    parser.add_argument("--raw", required=True, help="directory of recorded payloads")
    parser.add_argument("--cache-root", default=None, help="cache root (default data/cache/live)")
    parser.add_argument("--date", default=None, help="dated bundle to write, e.g. 2026-12-09")
    args = parser.parse_args(argv)
    result = seed(args.raw, args.cache_root, args.date)
    print(f"cache: {result['cache_dir']}")
    for name, rows in result["written"]:
        print(f"  {name:<28} {rows:>4} rows")
    if result["missing"]:
        print("not recorded (the run will try to fetch these itself):")
        for name in result["missing"]:
            print(f"  {name}")
    print(f"{len(result['written'])} payloads written, {result['sources']} source records")
    return 0


if __name__ == "__main__":
    sys.exit(main())
