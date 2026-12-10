"""Live NSE data: prices from Yahoo Finance, news from Google News RSS, filings from NSE.

All three are free, keyless and public, and all three are listed as acceptable
starting points in the promptwaves handbook (yfinance for prices; any source for
text, with terms respected and sources cited). Every request is cached on disk
with its URL and fetch time, so a run is reproducible, costs nothing to repeat,
and every citation can name where it came from.

Filings come from the exchange itself: NSE's public corporate-announcements
endpoint, one request per company, no cookie and no key. It answers a browser
User-Agent and drops a default one, which is why `UA` is sent on every request.
What this path keeps is the announcement subject and NSE's own summary of it, four
per company; the PDF behind each one is tens of megabytes, so it is read at freeze
time by `scripts/pull_nse_filings.py` and shipped in the frozen bundle, not pulled
inside a request.

What is *not* connected is stated rather than faked: there is no social feed, so
coordinated-hype detection has nothing to run on in a live pull. It says so in
`run_meta.json` and the README.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from .adapter import DataAdapter, Doc, PriceRow
from .live_fetch import (
    ANNOUNCEMENTS_DAYS,
    INDEX_SYMBOL,
    IST,
    MACRO_QUERIES,
    MAX_TICKERS,
    MIN_ROWS,
    MIN_USABLE,
    RSS,
    UNIVERSE,
    _announcements_parser,
    _announcements_url,
    _chart_url,
    _get,
    _macro_parser,
    _news_parser,
    _now,
    _prices_parser,
    _reliability,
)

# Where a pulled bundle lives. Three overrides, because the directory a run writes is
# also the directory a server has to find again, possibly after midnight IST:
#   CONVICTION_LIVE_CACHE      the root the dated bundles sit under (default below)
#   CONVICTION_LIVE_DATE       the dated bundle to use, instead of today in IST
#   CONVICTION_LIVE_CACHE_DIR  one exact directory, no date segment at all
# The bundle is named for the day it was pulled, so a run started at 23:50 IST and a
# request served at 00:10 IST otherwise disagree about where the data is.
CACHE_ENV = "CONVICTION_LIVE_CACHE"
DATE_ENV = "CONVICTION_LIVE_DATE"
DIR_ENV = "CONVICTION_LIVE_CACHE_DIR"
DEFAULT_CACHE_ROOT = "data/cache/live"

# The terms each source is used on, written into the bundle's meta.json and read back by
# `manifest()`. Module level so a recorded bundle can be written by the same definition
# instead of a copy that drifts (scripts/seed_live_cache.py).
TERMS = {
    "prices": (
        "Yahoo Finance public chart endpoint, the same upstream data the "
        "yfinance library uses; free, no key, personal/research use. Pulled "
        "and cached by this repository, not redistributed."
    ),
    "news": (
        "Google News RSS: headlines, publisher and links are kept per item; the "
        "article itself is never copied, only the headline and snippet the feed "
        "returns, with the publisher named."
    ),
    "filings": (
        "NSE corporate announcements, the public JSON behind the exchange's "
        "corporate-filings page: free, keyless, informational use under NSE's terms "
        "of use. The subject and NSE's summary are kept with the filing's own URL on "
        "nsearchives.nseindia.in, so a quote points at the exchange's copy; the PDF "
        "text is quoted from that copy and not redistributed."
    ),
}


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _today_ist() -> str:
    return datetime.now(IST).date().isoformat()


def cache_root_default() -> str:
    """The cache root, honouring CONVICTION_LIVE_CACHE."""
    return _env(CACHE_ENV) or DEFAULT_CACHE_ROOT


class LiveAdapter(DataAdapter):
    """Live NSE bundle with a disk cache that doubles as the audit trail."""

    def __init__(
        self,
        cache_root: str | None = None,
        refresh: bool = False,
        offline: bool = False,
        max_age_hours: float = 6.0,
        news_per_company: int = 6,
        symbols: Sequence[str] | None = None,
        deadline_seconds: float | None = None,
    ):
        self.cache_root = cache_root or cache_root_default()
        self.refresh = refresh
        self.offline = offline
        self.max_age_hours = max_age_hours
        self.news_per_company = news_per_company
        self.warnings: list[str] = []
        self.sources: list[dict] = []
        self.failed: dict[str, str] = {}  # ticker -> why it was dropped
        self._deadline = time.time() + deadline_seconds if deadline_seconds else None
        chosen = [u for u in UNIVERSE if symbols is None or u[0] in set(symbols)]
        if symbols is not None:
            unknown = sorted(set(symbols) - {u[0] for u in UNIVERSE})
            if unknown:
                self.warnings.append(f"not in the live universe, skipped: {', '.join(unknown)}")
        if len(chosen) > MAX_TICKERS:
            self.warnings.append(
                f"capped at {MAX_TICKERS} tickers per run; dropped "
                f"{', '.join(u[0] for u in chosen[MAX_TICKERS:])}"
            )
            chosen = chosen[:MAX_TICKERS]
        self._universe = chosen
        self._dir = self._resolve_cache_dir()
        self._meta = self._load_meta()
        self._prices: dict[str, list[PriceRow]] | None = None
        self._index: list[PriceRow] | None = None
        self._docs: list[Doc] | None = None
        self._companies = [s for s, _, _ in self._universe]
        self._sectors = {s: sector for s, _, sector in self._universe}
        self._names = {s: name for s, name, _ in self._universe}

    # ---- cache ---------------------------------------------------------------
    def _resolve_cache_dir(self) -> str:
        pinned = _env(DIR_ENV)
        if pinned:
            # an exact directory: the bundle keeps being used whatever the date is
            os.makedirs(pinned, exist_ok=True)
            return pinned
        os.makedirs(self.cache_root, exist_ok=True)
        today = _env(DATE_ENV) or _today_ist()
        preferred = os.path.join(self.cache_root, today)
        if self.offline:
            if os.path.exists(os.path.join(preferred, "meta.json")):
                return preferred
            dirs = sorted(
                d
                for d in os.listdir(self.cache_root)
                if os.path.isdir(os.path.join(self.cache_root, d))
            )
            if not dirs:
                raise RuntimeError(
                    f"offline mode but no cached live bundle under {self.cache_root}"
                )
            return os.path.join(self.cache_root, dirs[-1])
        if not self.refresh and os.path.exists(os.path.join(preferred, "meta.json")):
            age = time.time() - os.path.getmtime(os.path.join(preferred, "meta.json"))
            if age < self.max_age_hours * 3600:
                return preferred
        os.makedirs(preferred, exist_ok=True)
        return preferred

    def _load_meta(self) -> dict:
        path = os.path.join(self._dir, "meta.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                meta = json.load(fh)
            self.sources = meta.get("sources", [])
            return meta
        return {"fetched_at": None, "sources": []}

    def _write(self, name: str, payload: dict) -> None:
        with open(os.path.join(self._dir, name), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=1)

    def _read(self, name: str) -> dict | None:
        path = os.path.join(self._dir, name)
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def _record(self, provider: str, url: str, status: int, items: int, note: str = "") -> None:
        self.sources.append(
            {
                "provider": provider,
                "url": url,
                "http_status": status,
                "items": items,
                "fetched_at": _now(),
                "note": note,
            }
        )

    # ---- fetching ------------------------------------------------------------
    def _ensure(self, name: str, provider: str, url: str, parser) -> dict | None:
        cached = self._read(name)
        if cached and not self.refresh:
            return cached
        if self.offline:
            self.warnings.append(f"offline: {name} not in cache, skipped")
            return None
        try:
            status, payload = _get(url, deadline=self._deadline)
        except RuntimeError as exc:
            self.warnings.append(str(exc))
            self.failed[name] = str(exc)
            return None
        parsed = parser(payload)
        parsed["fetched_at"] = _now()
        parsed["url"] = url
        parsed["provider"] = provider
        self._write(name, parsed)
        self._record(provider, url, status, len(parsed.get("rows") or parsed.get("items") or []))
        return parsed

    def _expected_files(self) -> list[str]:
        names = [f"prices_{symbol}.json" for symbol, _, _ in self._universe]
        names.append("index.json")
        names += [f"news_{symbol}.json" for symbol, _, _ in self._universe]
        names += [f"filings_{symbol}.json" for symbol, _, _ in self._universe]
        names += [f"macro_{i}.json" for i in range(len(MACRO_QUERIES))]
        return names

    def _cache_complete(self) -> bool:
        return all(os.path.exists(os.path.join(self._dir, n)) for n in self._expected_files())

    def _fetch_all(self) -> None:
        if self._meta.get("fetched_at") and not self.refresh and self._cache_complete():
            return
        price_tasks = []
        for symbol, _name, _ in self._universe:
            price_tasks.append(
                (
                    f"prices_{symbol}.json",
                    "Yahoo Finance chart API",
                    _chart_url(f"{symbol}.NS"),
                    _prices_parser,
                )
            )
        price_tasks.append(
            ("index.json", "Yahoo Finance chart API", _chart_url(INDEX_SYMBOL), _prices_parser)
        )
        news_tasks = []
        for symbol, name, _ in self._universe:
            query = urllib.parse.quote_plus(f"{name} NSE")
            news_tasks.append(
                (f"news_{symbol}.json", "Google News RSS", RSS.format(query=query), _news_parser)
            )
        for i, query in enumerate(MACRO_QUERIES):
            news_tasks.append(
                (
                    f"macro_{i}.json",
                    "Google News RSS",
                    RSS.format(query=urllib.parse.quote_plus(query)),
                    _macro_parser,
                )
            )
        # Two at a time against the price endpoint: it rate-limits hard (429) and the cache
        # means we only pay this once per day.
        # The price endpoint rate-limits hard, so it gets one request at a time, paced.
        for task in price_tasks:
            if not os.path.exists(os.path.join(self._dir, task[0])):
                self._ensure(*task)
                time.sleep(1.6)
        # Filings before news: an exchange announcement carries more of a thesis than a
        # headline, and if a deadline cuts this run short the better evidence should be
        # the evidence that landed.
        today = datetime.now(IST)
        filing_tasks = [
            (
                f"filings_{symbol}.json",
                "NSE corporate announcements",
                _announcements_url(
                    symbol, today - timedelta(days=ANNOUNCEMENTS_DAYS), today
                ),
                _announcements_parser,
            )
            for symbol, _name, _ in self._universe
        ]
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda t: self._ensure(*t), filing_tasks))
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda t: self._ensure(*t), news_tasks))
        # anything the rate limiter refused gets one last slow, serial retry
        for task in price_tasks + news_tasks:
            if not os.path.exists(os.path.join(self._dir, task[0])):
                time.sleep(4.0)
                self._ensure(*task)
        self._meta = {
            "fetched_at": _now(),
            "cache_dir": self._dir,
            "sources": self.sources,
            "universe": self._companies,
            "index": INDEX_SYMBOL,
            "terms": dict(TERMS),
            # kept from an earlier write: a bundle recorded out of process says so, and a
            # later run that refetches the news must not quietly drop that provenance
            "recording": self._meta.get("recording"),
        }
        self._write("meta.json", self._meta)

    # ---- DataAdapter ---------------------------------------------------------
    def manifest(self) -> dict:
        return {
            "name": "live-nse",
            "as_of": self.as_of(),
            "index_code": "NIFTY 50 (^NSEI)",
            "companies": self._companies,
            "cache_dir": self._dir,
            "fetched_at": self._meta.get("fetched_at"),
            # how this bundle was recorded, when it was not pulled in-process
            "recording": self._meta.get("recording"),
            "sources": self._meta.get("sources", []),
            "terms": self._meta.get("terms", {}),
        }

    def companies(self) -> list[str]:
        return list(self._companies)

    def sectors(self) -> dict[str, str]:
        return dict(self._sectors)

    def _load_prices(self) -> None:
        if self._prices is not None:
            return
        self._fetch_all()
        prices: dict[str, list[PriceRow]] = {}
        for symbol in self._companies:
            payload = self._read(f"prices_{symbol}.json") or {}
            prices[symbol] = [
                PriceRow(
                    date=r["date"],
                    open=float(r["open"]),
                    high=float(r["high"]),
                    low=float(r["low"]),
                    close=float(r["close"]),
                    volume=float(r["volume"]),
                )
                for r in payload.get("rows", [])
            ]
        self._prices = prices
        idx = self._read("index.json") or {}
        self._index = [
            PriceRow(
                date=r["date"],
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                volume=float(r["volume"]),
            )
            for r in idx.get("rows", [])
        ]

    def prices(self, code: str) -> list[PriceRow]:
        self._load_prices()
        assert self._prices is not None
        return self._prices.get(code, [])

    def index(self) -> list[PriceRow]:
        self._load_prices()
        return self._index or []

    def as_of(self) -> str:
        self._load_prices()
        dates = [r.date for r in (self._index or [])]
        return max(dates) if dates else ""

    def docs(self) -> list[Doc]:
        if self._docs is not None:
            return self._docs
        self._fetch_all()
        docs: list[Doc] = []
        for symbol, _name, _ in self._universe:
            payload = self._read(f"news_{symbol}.json") or {}
            for i, item in enumerate(payload.get("items", [])):
                source = item.get("source") or "news"
                text = item["title"]
                if item.get("summary") and item["summary"] != item["title"]:
                    text = f"{item['title']}. {item['summary']}"
                docs.append(
                    Doc(
                        doc_id=f"{symbol}-NEWS-{i:02d}",
                        date=item["published"][:10],
                        kind="news",
                        source=source,
                        title=item["title"],
                        text=text,
                        reliability=_reliability(source),
                        company=symbol,
                        url=item.get("link"),
                        fetched_at=payload.get("fetched_at"),
                    )
                )
        for symbol, _name, _ in self._universe:
            payload = self._read(f"filings_{symbol}.json") or {}
            for i, item in enumerate(payload.get("items", []), start=1):
                text = item["title"]
                if item.get("summary") and item["summary"] != item["title"]:
                    text = f"{item['title']}. {item['summary']}"
                docs.append(
                    Doc(
                        doc_id=f"{symbol}-NSE-{i:02d}",
                        date=item["date"],
                        kind="filing",
                        source="NSE corporate announcements",
                        title=item["title"],
                        text=text,
                        reliability=0.95,  # an exchange filing is the highest-trust text here
                        company=symbol,
                        url=item.get("url"),
                        fetched_at=payload.get("fetched_at"),
                    )
                )
        for i, _ in enumerate(MACRO_QUERIES):
            payload = self._read(f"macro_{i}.json") or {}
            for j, item in enumerate(payload.get("items", [])):
                source = item.get("source") or "news"
                docs.append(
                    Doc(
                        doc_id=f"MACRO-{i}-{j:02d}",
                        date=item["published"][:10],
                        kind="macro",
                        source=source,
                        title=item["title"],
                        text=f"{item['title']}. {item.get('summary', '')}".strip(),
                        reliability=_reliability(source),
                        url=item.get("link"),
                        fetched_at=payload.get("fetched_at"),
                    )
                )
        docs.sort(key=lambda d: (d.date, d.doc_id))
        self._docs = docs
        if not any(d.kind == "filing" for d in docs):
            self.warnings.append(
                "the NSE announcements endpoint returned nothing for this pull, so there "
                "is no filing text: evidence is prices plus news that reports filing figures"
            )
        if not any(d.kind == "social" for d in docs):
            self.warnings.append(
                "no social feed connected: coordinated-hype detection has nothing to run on"
            )
        return docs

    def report(self) -> dict:
        self._load_prices()
        docs = self.docs()
        kinds: dict[str, int] = {}
        for d in docs:
            kinds[d.kind] = kinds.get(d.kind, 0) + 1
        sessions = {c: len(self.prices(c)) for c in self._companies}
        dates = [r.date for r in self.index()]
        return {
            "source": "live NSE via Yahoo Finance + Google News RSS",
            "cache_directory": self._dir,
            "fetched_at": self._meta.get("fetched_at"),
            "as_of": self.as_of(),
            "companies": len(self._companies),
            "sessions": {
                "min": min(sessions.values()) if sessions else 0,
                "max": max(sessions.values()) if sessions else 0,
                "first": dates[0] if dates else None,
                "last": dates[-1] if dates else None,
            },
            "index_rows": len(dates),
            "documents": kinds,
            # the live bundle has no filings source, and `inspect` prints this line for
            # every dataset; a missing key used to raise a KeyError there
            "filing_coverage": (
                f"{len({d.company for d in docs if d.kind == 'filing'})}"
                f"/{len(self._companies)}"
            ),
            "requests": len(self.sources),
            "warnings": self.warnings,
            "terms": self._meta.get("terms", {}),
        }

    def validate(self) -> None:
        self._load_prices()
        if not self.index():
            raise RuntimeError(
                "live index series is empty: no benchmark, cannot forecast relative returns"
                + (f" ({'; '.join(self.warnings[:2])})" if self.warnings else "")
            )
        usable = [c for c in self._companies if len(self.prices(c)) >= MIN_ROWS]
        for c in set(self._companies) - set(usable):
            self.failed[c] = f"fewer than {MIN_ROWS} price rows"
        if len(usable) < MIN_USABLE:
            raise RuntimeError(
                f"only {len(usable)} tickers have {MIN_ROWS}+ sessions, need {MIN_USABLE}"
            )
        self._companies = usable  # drop the ones that failed rather than forecast on nothing


def load_live(
    cache_root: str | None = None,
    refresh: bool = False,
    offline: bool = False,
    symbols: Sequence[str] | None = None,
    deadline_seconds: float | None = None,
) -> LiveAdapter:
    return LiveAdapter(
        cache_root=cache_root,
        refresh=refresh,
        offline=offline,
        symbols=symbols,
        deadline_seconds=deadline_seconds,
    )
