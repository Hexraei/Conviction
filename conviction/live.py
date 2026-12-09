"""Live NSE data: prices from Yahoo Finance, text from Google News RSS.

Both are free, keyless and public, and both are listed as acceptable starting
points in the promptwaves handbook (yfinance for prices; any source for text,
with terms respected and sources cited). Every request is cached on disk with
its URL and fetch time, so a run is reproducible, costs nothing to repeat, and
every citation can name where it came from.

What is *not* connected is stated rather than faked: there is no filings API in
this build (NSE and BSE both refuse anonymous API access), and no social feed.
The desk reads news items that report filing figures, and says so in
`run_meta.json` and the README.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple

from .adapter import DataAdapter, Doc, PriceRow

IST = timezone(timedelta(hours=5, minutes=30))
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0 Safari/537.36")
CHART_HOSTS = ("https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com")
CHART = "{host}/v8/finance/chart/{symbol}?range={range}&interval=1d"
RSS = "https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
INDEX_SYMBOL = "^NSEI"

# symbol, search name, sector. Sector labels are maintained here, not fetched,
# because Yahoo's sector endpoint now needs a crumb/cookie handshake.
UNIVERSE: List[Tuple[str, str, str]] = [
    ("RELIANCE", "Reliance Industries", "Energy"),
    ("ONGC", "ONGC", "Energy"),
    ("COALINDIA", "Coal India", "Energy"),
    ("TCS", "Tata Consultancy Services", "Information Technology"),
    ("INFY", "Infosys", "Information Technology"),
    ("HCLTECH", "HCL Technologies", "Information Technology"),
    ("WIPRO", "Wipro", "Information Technology"),
    ("HDFCBANK", "HDFC Bank", "Financials"),
    ("ICICIBANK", "ICICI Bank", "Financials"),
    ("SBIN", "State Bank of India", "Financials"),
    ("AXISBANK", "Axis Bank", "Financials"),
    ("BAJFINANCE", "Bajaj Finance", "Financials"),
    ("ITC", "ITC", "Consumer Staples"),
    ("HINDUNILVR", "Hindustan Unilever", "Consumer Staples"),
    ("LT", "Larsen Toubro", "Industrials"),
    ("BHARTIARTL", "Bharti Airtel", "Telecom"),
    ("MARUTI", "Maruti Suzuki", "Consumer Discretionary"),
    ("TATAMOTORS", "Tata Motors", "Consumer Discretionary"),
    ("SUNPHARMA", "Sun Pharmaceutical", "Health Care"),
    ("DRREDDY", "Dr Reddys Laboratories", "Health Care"),
    ("TATASTEEL", "Tata Steel", "Materials"),
    ("JSWSTEEL", "JSW Steel", "Materials"),
    ("ULTRACEMCO", "UltraTech Cement", "Materials"),
    ("NTPC", "NTPC", "Utilities"),
    ("POWERGRID", "Power Grid Corporation", "Utilities"),
]

# Five large caps from five sectors: the default `live5` bundle. Small on purpose: six price
# requests and eight news requests, which a rate-limited endpoint can still serve.
FIVE = ("RELIANCE", "TCS", "HDFCBANK", "ITC", "LT")
MAX_TICKERS = 25            # cap per run: more than this is refused with a warning, never fetched
MIN_USABLE = 4              # the forecast ranks names against each other and needs at least four
MIN_ROWS = 65               # sessions needed for a 60-session volatility estimate

MACRO_QUERIES = [
    "RBI repo rate decision",
    "India CPI inflation latest",
    "Nifty 50 market outlook",
]

HIGH_TRUST = {"reuters", "bloomberg", "press trust of india", "pti", "business standard",
              "the economic times", "economic times", "mint", "livemint", "moneycontrol",
              "cnbc", "cnbc-tv18", "the hindu", "financial express", "nse india", "sebi",
              "bse india", "the hindu business line", "businessline"}
MID_TRUST = {"kotak neo", "upstox", "zerodha", "angel one", "5paisa", "investing.com",
             "yahoo finance", "business today", "ndtv profit", "zeebiz", "goodreturns",
             "india today", "news18", "times of india", "the times of india", "forbes india",
             "outlook business", "trendlyne", "tickertape"}


def _now() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _swap_host(url: str) -> str:
    """Yahoo runs two equivalent hosts; a 429 on one usually clears on the other."""
    for host in CHART_HOSTS:
        if host in url:
            other = CHART_HOSTS[1] if host == CHART_HOSTS[0] else CHART_HOSTS[0]
            return url.replace(host, other)
    return url


def _get(url: str, timeout: int = 25, retries: int = 2,
         deadline: Optional[float] = None) -> Tuple[int, bytes]:
    """Fetch with backoff and host rotation. A 429 means slow down, not fail.

    `deadline` is a `time.time()` after which no backoff is slept: the request fails
    instead, so a rate-limited endpoint cannot hold a run for minutes.
    """
    last: Optional[Exception] = None
    for attempt in range(retries + 1):
        if deadline is not None and time.time() >= deadline:
            raise RuntimeError(f"could not fetch {url}: out of time ({last})")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            last = exc
            if attempt < retries:
                if exc.code == 429:
                    url = _swap_host(url)
                    wait = 20.0 * (attempt + 1)         # a 429 is a cooldown, not a blip
                    if deadline is not None and time.time() + wait > deadline:
                        raise RuntimeError(f"could not fetch {url}: rate limited (HTTP 429), out of time")
                    time.sleep(wait)
                else:
                    time.sleep(1.0 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError) as exc:
            last = exc
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"could not fetch {url}: {last}")


def _chart_url(symbol: str, rng: str = "2y", host: str = CHART_HOSTS[1]) -> str:
    return CHART.format(host=host, symbol=urllib.parse.quote(symbol), range=rng)


def _chart_rows(payload: bytes) -> Tuple[List[Dict], Dict]:
    data = json.loads(payload)
    result = (data.get("chart") or {}).get("result") or []
    if not result:
        return [], {}
    res = result[0]
    meta = res.get("meta") or {}
    stamps = res.get("timestamp") or []
    quote = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    closes = quote.get("close") or []
    rows: List[Dict] = []
    for i, stamp in enumerate(stamps):
        close = closes[i] if i < len(closes) else None
        if close is None:
            continue
        day = datetime.fromtimestamp(stamp, tz=IST).date().isoformat()
        rows.append({"date": day,
                     "open": (quote.get("open") or [close] * len(stamps))[i] or close,
                     "high": (quote.get("high") or [close] * len(stamps))[i] or close,
                     "low": (quote.get("low") or [close] * len(stamps))[i] or close,
                     "close": close,
                     "volume": (quote.get("volume") or [0] * len(stamps))[i] or 0})
    return rows, {"currency": meta.get("currency"), "exchange": meta.get("fullExchangeName"),
                  "symbol": meta.get("symbol"), "timezone": meta.get("exchangeTimezoneName")}


def _rss_items(payload: bytes, limit: int) -> List[Dict]:
    root = ET.fromstring(payload)
    items = []
    for node in root.findall(".//item"):
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        pub = (node.findtext("pubDate") or "").strip()
        summary = re.sub(r"<[^>]+>", " ", node.findtext("description") or "")
        summary = re.sub(r"\s+", " ", summary).strip()
        src_node = node.find("source")
        source = (src_node.text or "").strip() if src_node is not None else ""
        source_url = src_node.get("url") if src_node is not None else ""
        if not title:
            continue
        try:
            published = datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc)
        except ValueError:
            published = datetime.now(timezone.utc)
        items.append({"title": title, "link": link, "summary": summary, "source": source,
                      "source_url": source_url,
                      "published": published.astimezone(IST).isoformat(timespec="seconds")})
    items.sort(key=lambda i: i["published"], reverse=True)
    return items[:limit]


def _prices_parser(payload: bytes) -> Dict:
    rows, meta = _chart_rows(payload)
    return {"rows": rows, "meta": meta}


def _news_parser(payload: bytes) -> Dict:
    return {"items": _rss_items(payload, 6)}


def _macro_parser(payload: bytes) -> Dict:
    return {"items": _rss_items(payload, 5)}


def _reliability(source: str) -> float:
    key = (source or "").strip().lower()
    if key in HIGH_TRUST:
        return 0.9
    if key in MID_TRUST:
        return 0.7
    return 0.45


class LiveAdapter(DataAdapter):
    """Live NSE bundle with a disk cache that doubles as the audit trail."""

    def __init__(self, cache_root: str = "data/cache/live", refresh: bool = False,
                 offline: bool = False, max_age_hours: float = 6.0,
                 news_per_company: int = 6, symbols: Optional[Sequence[str]] = None,
                 deadline_seconds: Optional[float] = None):
        self.cache_root = cache_root
        self.refresh = refresh
        self.offline = offline
        self.max_age_hours = max_age_hours
        self.news_per_company = news_per_company
        self.warnings: List[str] = []
        self.sources: List[Dict] = []
        self.failed: Dict[str, str] = {}          # ticker -> why it was dropped
        self._deadline = time.time() + deadline_seconds if deadline_seconds else None
        chosen = [u for u in UNIVERSE if symbols is None or u[0] in set(symbols)]
        if symbols is not None:
            unknown = sorted(set(symbols) - {u[0] for u in UNIVERSE})
            if unknown:
                self.warnings.append(f"not in the live universe, skipped: {', '.join(unknown)}")
        if len(chosen) > MAX_TICKERS:
            self.warnings.append(f"capped at {MAX_TICKERS} tickers per run; dropped "
                                 f"{', '.join(u[0] for u in chosen[MAX_TICKERS:])}")
            chosen = chosen[:MAX_TICKERS]
        self._universe = chosen
        self._dir = self._resolve_cache_dir()
        self._meta = self._load_meta()
        self._prices: Optional[Dict[str, List[PriceRow]]] = None
        self._index: Optional[List[PriceRow]] = None
        self._docs: Optional[List[Doc]] = None
        self._companies = [s for s, _, _ in self._universe]
        self._sectors = {s: sector for s, _, sector in self._universe}
        self._names = {s: name for s, name, _ in self._universe}

    # ---- cache ---------------------------------------------------------------
    def _resolve_cache_dir(self) -> str:
        os.makedirs(self.cache_root, exist_ok=True)
        today = datetime.now(IST).date().isoformat()
        preferred = os.path.join(self.cache_root, today)
        if self.offline:
            dirs = sorted(d for d in os.listdir(self.cache_root)
                          if os.path.isdir(os.path.join(self.cache_root, d)))
            if not dirs:
                raise RuntimeError(f"offline mode but no cached live bundle under {self.cache_root}")
            return os.path.join(self.cache_root, dirs[-1])
        if not self.refresh and os.path.exists(os.path.join(preferred, "meta.json")):
            age = time.time() - os.path.getmtime(os.path.join(preferred, "meta.json"))
            if age < self.max_age_hours * 3600:
                return preferred
        os.makedirs(preferred, exist_ok=True)
        return preferred

    def _load_meta(self) -> Dict:
        path = os.path.join(self._dir, "meta.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                meta = json.load(fh)
            self.sources = meta.get("sources", [])
            return meta
        return {"fetched_at": None, "sources": []}

    def _write(self, name: str, payload: Dict) -> None:
        with open(os.path.join(self._dir, name), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=1)

    def _read(self, name: str) -> Optional[Dict]:
        path = os.path.join(self._dir, name)
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def _record(self, provider: str, url: str, status: int, items: int, note: str = "") -> None:
        self.sources.append({"provider": provider, "url": url, "http_status": status,
                             "items": items, "fetched_at": _now(), "note": note})

    # ---- fetching ------------------------------------------------------------
    def _ensure(self, name: str, provider: str, url: str, parser) -> Optional[Dict]:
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

    def _expected_files(self) -> List[str]:
        names = [f"prices_{symbol}.json" for symbol, _, _ in self._universe]
        names.append("index.json")
        names += [f"news_{symbol}.json" for symbol, _, _ in self._universe]
        names += [f"macro_{i}.json" for i in range(len(MACRO_QUERIES))]
        return names

    def _cache_complete(self) -> bool:
        return all(os.path.exists(os.path.join(self._dir, n)) for n in self._expected_files())

    def _index_from_older_cache(self) -> List[PriceRow]:
        """If today's index fetch failed, reuse the last non-empty index.json on disk."""
        parent = os.path.dirname(self._dir)
        if not os.path.isdir(parent):
            return []
        for day in sorted(os.listdir(parent), reverse=True):
            path = os.path.join(parent, day, "index.json")
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as fh:
                rows = (json.load(fh).get("rows") or [])
            if rows:
                self.warnings.append(f"live index was empty in {self._dir}; reusing index from {day}")
                return [PriceRow(date=r["date"], open=float(r["open"]), high=float(r["high"]),
                                 low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]))
                        for r in rows]
        return []

    def _fetch_all(self) -> None:
        if self._meta.get("fetched_at") and not self.refresh and self._cache_complete():
            return
        price_tasks = []
        for symbol, name, _ in self._universe:
            price_tasks.append((f"prices_{symbol}.json", "Yahoo Finance chart API",
                                _chart_url(f"{symbol}.NS"), _prices_parser))
        price_tasks.append(("index.json", "Yahoo Finance chart API",
                            _chart_url(INDEX_SYMBOL), _prices_parser))
        news_tasks = []
        for symbol, name, _ in self._universe:
            query = urllib.parse.quote_plus(f"{name} NSE")
            news_tasks.append((f"news_{symbol}.json", "Google News RSS", RSS.format(query=query), _news_parser))
        for i, query in enumerate(MACRO_QUERIES):
            news_tasks.append((f"macro_{i}.json", "Google News RSS",
                               RSS.format(query=urllib.parse.quote_plus(query)), _macro_parser))
        # Two at a time against the price endpoint: it rate-limits hard (429) and the cache
        # means we only pay this once per day.
        # The price endpoint rate-limits hard, so it gets one request at a time, paced.
        for task in price_tasks:
            if not os.path.exists(os.path.join(self._dir, task[0])):
                self._ensure(*task)
                time.sleep(1.6)
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda t: self._ensure(*t), news_tasks))
        # anything the rate limiter refused gets one last slow, serial retry
        for task in price_tasks + news_tasks:
            if not os.path.exists(os.path.join(self._dir, task[0])):
                time.sleep(4.0)
                self._ensure(*task)
        self._meta = {"fetched_at": _now(), "cache_dir": self._dir, "sources": self.sources,
                      "universe": self._companies, "index": INDEX_SYMBOL,
                      "terms": {
                          "prices": ("Yahoo Finance public chart endpoint, the same upstream data the "
                                     "yfinance library uses; free, no key, personal/research use. Pulled "
                                     "and cached by this repository, not redistributed."),
                          "news": ("Google News RSS: headlines, publisher and links are kept per item; the "
                                   "article itself is never copied, only the headline and snippet the feed "
                                   "returns, with the publisher named."),
                      }}
        self._write("meta.json", self._meta)

    # ---- DataAdapter ---------------------------------------------------------
    def manifest(self) -> Dict:
        return {"name": "live-nse", "as_of": self.as_of(), "index_code": "NIFTY 50 (^NSEI)",
                "companies": self._companies, "cache_dir": self._dir,
                "fetched_at": self._meta.get("fetched_at"), "sources": self._meta.get("sources", []),
                "terms": self._meta.get("terms", {})}

    def companies(self) -> List[str]:
        return list(self._companies)

    def sectors(self) -> Dict[str, str]:
        return dict(self._sectors)

    def _load_prices(self) -> None:
        if self._prices is not None:
            return
        self._fetch_all()
        prices: Dict[str, List[PriceRow]] = {}
        for symbol in self._companies:
            payload = self._read(f"prices_{symbol}.json") or {}
            prices[symbol] = [PriceRow(date=r["date"], open=float(r["open"]), high=float(r["high"]),
                                       low=float(r["low"]), close=float(r["close"]),
                                       volume=float(r["volume"])) for r in payload.get("rows", [])]
        self._prices = prices
        idx = self._read("index.json") or {}
        self._index = [PriceRow(date=r["date"], open=float(r["open"]), high=float(r["high"]),
                                low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]))
                       for r in idx.get("rows", [])]
        if not self._index:
            self._index = self._index_from_older_cache()

    def prices(self, code: str) -> List[PriceRow]:
        self._load_prices()
        assert self._prices is not None
        return self._prices.get(code, [])

    def index(self) -> List[PriceRow]:
        self._load_prices()
        return self._index or []

    def as_of(self) -> str:
        self._load_prices()
        dates = [r.date for r in (self._index or [])]
        return max(dates) if dates else ""

    def docs(self) -> List[Doc]:
        if self._docs is not None:
            return self._docs
        self._fetch_all()
        docs: List[Doc] = []
        for symbol, name, _ in self._universe:
            payload = self._read(f"news_{symbol}.json") or {}
            for i, item in enumerate(payload.get("items", [])):
                source = item.get("source") or "news"
                text = item["title"]
                if item.get("summary") and item["summary"] != item["title"]:
                    text = f"{item['title']}. {item['summary']}"
                docs.append(Doc(doc_id=f"{symbol}-NEWS-{i:02d}", date=item["published"][:10],
                                kind="news", source=source, title=item["title"], text=text,
                                reliability=_reliability(source), company=symbol,
                                url=item.get("link"), fetched_at=payload.get("fetched_at")))
        for i, _ in enumerate(MACRO_QUERIES):
            payload = self._read(f"macro_{i}.json") or {}
            for j, item in enumerate(payload.get("items", [])):
                source = item.get("source") or "news"
                docs.append(Doc(doc_id=f"MACRO-{i}-{j:02d}", date=item["published"][:10], kind="macro",
                                source=source, title=item["title"],
                                text=f"{item['title']}. {item.get('summary','')}".strip(),
                                reliability=_reliability(source), url=item.get("link"),
                                fetched_at=payload.get("fetched_at")))
        docs.sort(key=lambda d: (d.date, d.doc_id))
        self._docs = docs
        if not any(d.kind == "filing" for d in docs):
            self.warnings.append("no filings source connected (NSE and BSE refuse anonymous API access): "
                                 "evidence is prices plus news that reports filing figures")
        if not any(d.kind == "social" for d in docs):
            self.warnings.append("no social feed connected: coordinated-hype detection has nothing to run on")
        return docs

    def report(self) -> Dict:
        self._load_prices()
        docs = self.docs()
        kinds: Dict[str, int] = {}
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
            "sessions": {"min": min(sessions.values()) if sessions else 0,
                         "max": max(sessions.values()) if sessions else 0,
                         "first": dates[0] if dates else None, "last": dates[-1] if dates else None},
            "index_rows": len(dates),
            "documents": kinds,
            "requests": len(self.sources),
            "warnings": self.warnings,
            "terms": self._meta.get("terms", {}),
        }

    def validate(self) -> None:
        self._load_prices()
        if not self.index():
            raise RuntimeError("live index series is empty: no benchmark, cannot forecast relative returns"
                               + (f" ({'; '.join(self.warnings[:2])})" if self.warnings else ""))
        usable = [c for c in self._companies if len(self.prices(c)) >= MIN_ROWS]
        for c in set(self._companies) - set(usable):
            self.failed[c] = "fewer than %d price rows" % MIN_ROWS
        if len(usable) < MIN_USABLE:
            raise RuntimeError(f"only {len(usable)} tickers have {MIN_ROWS}+ sessions, need {MIN_USABLE}")
        self._companies = usable            # drop the ones that failed rather than forecast on nothing


def load_live(cache_root: str = "data/cache/live", refresh: bool = False,
              offline: bool = False, symbols: Optional[Sequence[str]] = None,
              deadline_seconds: Optional[float] = None) -> LiveAdapter:
    return LiveAdapter(cache_root=cache_root, refresh=refresh, offline=offline, symbols=symbols,
                       deadline_seconds=deadline_seconds)
