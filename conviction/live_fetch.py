"""Live-data constants and fetch/parse helpers: universe, Yahoo and RSS parsing, trust."""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36"
)
CHART_HOSTS = ("https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com")
CHART = "{host}/v8/finance/chart/{symbol}?range={range}&interval=1d"
RSS = "https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
INDEX_SYMBOL = "^NSEI"

# A third-party response is read to a cap, not to exhaustion: a feed or a two-year daily
# chart is far under 2 MB, and anything larger is refused rather than buffered.
MAX_RESPONSE_BYTES = 2_000_000
DTD_MARKERS = (b"<!DOCTYPE", b"<!ENTITY")

# symbol, search name, sector. Sector labels are maintained here, not fetched,
# because Yahoo's sector endpoint now needs a crumb/cookie handshake.
UNIVERSE: list[tuple[str, str, str]] = [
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
MAX_TICKERS = 25  # cap per run: more than this is refused with a warning, never fetched
MIN_USABLE = 4  # the forecast ranks names against each other and needs at least four
MIN_ROWS = 65  # sessions needed for a 60-session volatility estimate

MACRO_QUERIES = [
    "RBI repo rate decision",
    "India CPI inflation latest",
    "Nifty 50 market outlook",
]

HIGH_TRUST = {
    "reuters",
    "bloomberg",
    "press trust of india",
    "pti",
    "business standard",
    "the economic times",
    "economic times",
    "mint",
    "livemint",
    "moneycontrol",
    "cnbc",
    "cnbc-tv18",
    "the hindu",
    "financial express",
    "nse india",
    "sebi",
    "bse india",
    "the hindu business line",
    "businessline",
}
MID_TRUST = {
    "kotak neo",
    "upstox",
    "zerodha",
    "angel one",
    "5paisa",
    "investing.com",
    "yahoo finance",
    "business today",
    "ndtv profit",
    "zeebiz",
    "goodreturns",
    "india today",
    "news18",
    "times of india",
    "the times of india",
    "forbes india",
    "outlook business",
    "trendlyne",
    "tickertape",
}


def _now() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _swap_host(url: str) -> str:
    """Yahoo runs two equivalent hosts; a 429 on one usually clears on the other."""
    for host in CHART_HOSTS:
        if host in url:
            other = CHART_HOSTS[1] if host == CHART_HOSTS[0] else CHART_HOSTS[0]
            return url.replace(host, other)
    return url


def _get(
    url: str, timeout: int = 25, retries: int = 2, deadline: float | None = None
) -> tuple[int, bytes]:
    """Fetch with backoff and host rotation. A 429 means slow down, not fail.

    `deadline` is a `time.time()` after which no backoff is slept: the request fails
    instead, so a rate-limited endpoint cannot hold a run for minutes.
    """
    last: Exception | None = None
    for attempt in range(retries + 1):
        if deadline is not None and time.time() >= deadline:
            raise RuntimeError(f"could not fetch {url}: out of time ({last})")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, _read_capped(resp, url)
        except urllib.error.HTTPError as exc:
            last = exc
            if attempt < retries:
                if exc.code == 429:
                    url = _swap_host(url)
                    wait = 20.0 * (attempt + 1)  # a 429 is a cooldown, not a blip
                    if deadline is not None and time.time() + wait > deadline:
                        raise RuntimeError(
                            f"could not fetch {url}: rate limited (HTTP 429), out of time"
                        ) from exc
                    time.sleep(wait)
                else:
                    time.sleep(1.0 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError) as exc:
            last = exc
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"could not fetch {url}: {last}")


def _read_capped(resp, url: str) -> bytes:
    """Read a response body to the cap; a larger one is refused instead of buffered."""
    body = resp.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError(f"could not fetch {url}: response over {MAX_RESPONSE_BYTES} bytes")
    return body


def _refuse_dtd(payload: bytes) -> None:
    """An RSS feed has no business declaring a DTD; refuse one before a parser reads it."""
    upper = payload.upper()
    for marker in DTD_MARKERS:
        if marker in upper:
            raise ValueError(f"refused an RSS payload that declares {marker.decode()}")


def _chart_url(symbol: str, rng: str = "2y", host: str = CHART_HOSTS[1]) -> str:
    return CHART.format(host=host, symbol=urllib.parse.quote(symbol), range=rng)


def _chart_rows(payload: bytes) -> tuple[list[dict], dict]:
    data = json.loads(payload)
    result = (data.get("chart") or {}).get("result") or []
    if not result:
        return [], {}
    res = result[0]
    meta = res.get("meta") or {}
    stamps = res.get("timestamp") or []
    quote = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    closes = quote.get("close") or []
    rows: list[dict] = []
    for i, stamp in enumerate(stamps):
        close = closes[i] if i < len(closes) else None
        if close is None:
            continue
        day = datetime.fromtimestamp(stamp, tz=IST).date().isoformat()
        rows.append(
            {
                "date": day,
                "open": (quote.get("open") or [close] * len(stamps))[i] or close,
                "high": (quote.get("high") or [close] * len(stamps))[i] or close,
                "low": (quote.get("low") or [close] * len(stamps))[i] or close,
                "close": close,
                "volume": (quote.get("volume") or [0] * len(stamps))[i] or 0,
            }
        )
    return rows, {
        "currency": meta.get("currency"),
        "exchange": meta.get("fullExchangeName"),
        "symbol": meta.get("symbol"),
        "timezone": meta.get("exchangeTimezoneName"),
    }


def _rss_items(payload: bytes, limit: int) -> list[dict]:
    _refuse_dtd(payload)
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
            published = datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %Z").replace(
                tzinfo=timezone.utc
            )
        except ValueError:
            published = datetime.now(timezone.utc)
        items.append(
            {
                "title": title,
                "link": link,
                "summary": summary,
                "source": source,
                "source_url": source_url,
                "published": published.astimezone(IST).isoformat(timespec="seconds"),
            }
        )
    items.sort(key=lambda i: i["published"] or "", reverse=True)
    return items[:limit]


def _prices_parser(payload: bytes) -> dict:
    rows, meta = _chart_rows(payload)
    return {"rows": rows, "meta": meta}


def _news_parser(payload: bytes) -> dict:
    return {"items": _rss_items(payload, 6)}


def _macro_parser(payload: bytes) -> dict:
    return {"items": _rss_items(payload, 5)}


def _reliability(source: str) -> float:
    key = (source or "").strip().lower()
    if key in HIGH_TRUST:
        return 0.9
    if key in MID_TRUST:
        return 0.7
    return 0.45
