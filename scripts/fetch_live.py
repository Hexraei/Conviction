#!/usr/bin/env python3
"""Fetch NSE market data into the same on-disk bundle shape JsonDatasetAdapter reads.

Sources, in order: Yahoo Finance chart API (.NS tickers, ^NSEI index), optional NSE MCP
(not wired here if unavailable), optional jugaad-data, last good disk cache, then copy stub.

The HTTP server never blocks on this script: run it on a schedule and point --dataset at the
output folder. Conviction serves whatever snapshot is already on disk.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from conviction.live import (  # noqa: E402
    INDEX_SYMBOL, MACRO_QUERIES, UNIVERSE, LiveAdapter, _chart_url, _get, _chart_rows,
    _rss_items, RSS, UA, _reliability,
)
import urllib.parse  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))


def _now() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _yfinance_bundle(cache_dir: str) -> Tuple[bool, str]:
    os.makedirs(cache_dir, exist_ok=True)
    try:
        ad = LiveAdapter(cache_root=os.path.dirname(cache_dir), refresh=True)
        ad._dir = cache_dir
        ad._fetch_all()
        ad.validate()
        return True, "yahoo_finance"
    except Exception as exc:
        return False, str(exc)


def _jugaad_bundle(cache_dir: str) -> Tuple[bool, str]:
    try:
        from jugaad_data.nse import stock_df, index_df  # type: ignore
    except ImportError:
        return False, "jugaad-data not installed"
    try:
        os.makedirs(cache_dir, exist_ok=True)
        rows: List[Dict] = []
        for symbol, _, _ in UNIVERSE:
            df = stock_df(symbol, from_date=datetime(2024, 1, 1), to_date=datetime.now())
            for _, r in df.iterrows():
                rows.append({"date": str(r["DATE"])[:10], "code": symbol,
                             "open": float(r["OPEN"]), "high": float(r["HIGH"]),
                             "low": float(r["LOW"]), "close": float(r["CLOSE"]),
                             "volume": float(r.get("VOLUME", 0))})
        idx = index_df("NIFTY 50", from_date=datetime(2024, 1, 1), to_date=datetime.now())
        index_rows = []
        for _, r in idx.iterrows():
            index_rows.append({"date": str(r["DATE"])[:10], "open": float(r["OPEN"]),
                               "high": float(r["HIGH"]), "low": float(r["LOW"]),
                               "close": float(r["CLOSE"]), "volume": float(r.get("VOLUME", 0))})
        _write_bundle(cache_dir, rows, index_rows, [], [], note="jugaad-data")
        return True, "jugaad-data"
    except Exception as exc:
        return False, str(exc)


def _cache_bundle(live_root: str, cache_dir: str) -> Tuple[bool, str]:
    if not os.path.isdir(live_root):
        return False, "no cache root"
    days = sorted(d for d in os.listdir(live_root) if os.path.isdir(os.path.join(live_root, d)))
    for day in reversed(days):
        src = os.path.join(live_root, day)
        if os.path.exists(os.path.join(src, "meta.json")) or os.path.exists(os.path.join(src, "index.json")):
            if os.path.abspath(src) != os.path.abspath(cache_dir):
                for name in os.listdir(src):
                    s, dpath = os.path.join(src, name), os.path.join(cache_dir, name)
                    if os.path.isfile(s):
                        shutil.copy2(s, dpath)
            return True, f"disk_cache:{day}"
    return False, "cache empty"


def _stub_bundle(cache_dir: str) -> Tuple[bool, str]:
    stub = os.path.join(ROOT, "data", "stub")
    if not os.path.isdir(stub):
        return False, "stub missing"
    os.makedirs(cache_dir, exist_ok=True)
    for name in os.listdir(stub):
        s, d = os.path.join(stub, name), os.path.join(cache_dir, name)
        if os.path.isfile(s):
            shutil.copy2(s, d)
    return True, "stub"


def _write_bundle(cache_dir: str, price_rows: List[Dict], index_rows: List[Dict],
                  news_docs: List[Dict], macro_docs: List[Dict], note: str) -> None:
    os.makedirs(cache_dir, exist_ok=True)
    companies = [{"code": s, "sector": sec} for s, _, sec in UNIVERSE]
    with open(os.path.join(cache_dir, "companies.json"), "w", encoding="utf-8") as fh:
        json.dump(companies, fh, indent=1)
    with open(os.path.join(cache_dir, "prices.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["date", "code", "open", "high", "low", "close", "volume"])
        w.writeheader()
        for r in price_rows:
            w.writerow(r)
    with open(os.path.join(cache_dir, "index.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["date", "open", "high", "low", "close", "volume"])
        w.writeheader()
        for r in index_rows:
            w.writerow({k: r[k] for k in ("date", "open", "high", "low", "close", "volume")})
    with open(os.path.join(cache_dir, "news.jsonl"), "w", encoding="utf-8") as fh:
        for doc in news_docs:
            fh.write(json.dumps(doc, ensure_ascii=False) + "\n")
    with open(os.path.join(cache_dir, "macro.jsonl"), "w", encoding="utf-8") as fh:
        for doc in macro_docs:
            fh.write(json.dumps(doc, ensure_ascii=False) + "\n")
    dates = [r["date"] for r in index_rows] or [r["date"] for r in price_rows]
    with open(os.path.join(cache_dir, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "live-nse-bundle", "as_of": max(dates) if dates else "",
                   "index_code": "NIFTY 50", "companies": [c["code"] for c in companies],
                   "fetched_at": _now(), "source_note": note}, fh, indent=1)


def _live_cache_to_bundle(cache_dir: str, live_cache: str) -> None:
    """Convert a LiveAdapter JSON cache day into adapter-ready CSV/JSONL files."""
    price_rows: List[Dict] = []
    for symbol, _, _ in UNIVERSE:
        path = os.path.join(live_cache, f"prices_{symbol}.json")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
        for r in payload.get("rows", []):
            price_rows.append({"date": r["date"], "code": symbol, "open": r["open"], "high": r["high"],
                               "low": r["low"], "close": r["close"], "volume": r["volume"]})
    idx_path = os.path.join(live_cache, "index.json")
    index_rows = []
    if os.path.exists(idx_path):
        with open(idx_path, encoding="utf-8") as fh:
            index_rows = json.load(fh).get("rows", [])
    news_docs: List[Dict] = []
    for symbol, name, _ in UNIVERSE:
        npath = os.path.join(live_cache, f"news_{symbol}.json")
        if not os.path.exists(npath):
            continue
        with open(npath, encoding="utf-8") as fh:
            items = json.load(fh).get("items", [])
        for i, item in enumerate(items):
            source = item.get("source") or "news"
            text = item["title"]
            if item.get("summary") and item["summary"] != item["title"]:
                text = f"{item['title']}. {item['summary']}"
            news_docs.append({"doc_id": f"{symbol}-NEWS-{i:02d}", "date": item["published"][:19],
                              "company": symbol, "title": item["title"], "text": text,
                              "source": source, "reliability": _reliability(source)})
    macro_docs: List[Dict] = []
    for i, _ in enumerate(MACRO_QUERIES):
        mpath = os.path.join(live_cache, f"macro_{i}.json")
        if not os.path.exists(mpath):
            continue
        with open(mpath, encoding="utf-8") as fh:
            items = json.load(fh).get("items", [])
        for j, item in enumerate(items):
            macro_docs.append({"event_id": f"MACRO-{i}-{j:02d}", "date": item["published"][:19],
                               "title": item["title"],
                               "text": f"{item['title']}. {item.get('summary','')}".strip(),
                               "source": item.get("source") or "news",
                               "reliability": _reliability(item.get("source") or "news")})
    _write_bundle(cache_dir, price_rows, index_rows, news_docs, macro_docs, note="yahoo_finance")


def fetch(out_dir: str, cache_root: str = "data/cache/live") -> Dict:
    os.makedirs(out_dir, exist_ok=True)
    tried = []
    ok, detail = _yfinance_bundle(os.path.join(cache_root, datetime.now(IST).date().isoformat()))
    tried.append({"source": "yfinance", "ok": ok, "detail": detail})
    if ok:
        day = datetime.now(IST).date().isoformat()
        _live_cache_to_bundle(out_dir, os.path.join(cache_root, day))
        return {"out": out_dir, "source": "yfinance", "tried": tried}
    ok, detail = _jugaad_bundle(out_dir)
    tried.append({"source": "jugaad-data", "ok": ok, "detail": detail})
    if ok:
        return {"out": out_dir, "source": "jugaad-data", "tried": tried}
    ok, detail = _cache_bundle(cache_root, out_dir)
    tried.append({"source": "disk_cache", "ok": ok, "detail": detail})
    if ok:
        meta = json.loads(open(os.path.join(out_dir, "manifest.json"), encoding="utf-8").read()) if \
            os.path.exists(os.path.join(out_dir, "manifest.json")) else {}
        return {"out": out_dir, "source": "disk_cache", "tried": tried, "manifest": meta}
    ok, detail = _stub_bundle(out_dir)
    tried.append({"source": "stub", "ok": ok, "detail": detail})
    return {"out": out_dir, "source": "stub", "tried": tried}


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch live NSE data into an adapter-ready bundle")
    parser.add_argument("--out", default="data/live", help="Output bundle directory")
    parser.add_argument("--cache-root", default="data/cache/live", help="Yahoo cache root")
    args = parser.parse_args()
    result = fetch(args.out, args.cache_root)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()