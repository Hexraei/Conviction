"""Live-data constants and fetch/parse helpers: universe, Yahoo and RSS parsing, trust."""

from __future__ import annotations

import html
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
# NSE's own corporate-announcements endpoint, the public JSON behind the exchange's
# corporate-filings page. Free, keyless and cookie-free, but it needs a browser
# User-Agent: a default curl or urllib UA has its connection dropped or times out, which
# reads like a network fault rather than a refusal. The `.in` host is the one that
# answers; www.nseindia.com 301s to it.
ANNOUNCEMENTS = (
    "https://www.nseindia.in/api/corporate-announcements"
    "?index=equities&symbol={symbol}&from_date={frm}&to_date={to}"
)
ANNOUNCEMENTS_DAYS = 120  # how far back a live pull asks
ANNOUNCEMENTS_PER_COMPANY = 4  # a live pull keeps summaries; the frozen bundle keeps PDFs
INDEX_SYMBOL = "^NSEI"

# A third-party response is read to a cap, not to exhaustion: a feed or a two-year daily
# chart is far under 2 MB, and anything larger is refused rather than buffered.
MAX_RESPONSE_BYTES = 2_000_000
DTD_MARKERS = (b"<!DOCTYPE", b"<!ENTITY")

# symbol, search name, sector. Sector labels are maintained here, not fetched,
# because Yahoo's sector endpoint now needs a crumb/cookie handshake.
#
# TATAMOTORS was here and no longer resolves at Yahoo ("No results for
# 'TATAMOTORS.NS'"): the 2025 demerger left the passenger-vehicle business trading as
# TMPV. A dead symbol is not cosmetic, because the adapter retries it on every run and
# drops it with a warning, so the universe names TMPV.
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
    ("TMPV", "Tata Motors Passenger Vehicles", "Consumer Discretionary"),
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
        title = html.unescape(node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        pub = (node.findtext("pubDate") or "").strip()
        src_node = node.find("source")
        source = html.unescape(src_node.text or "").strip() if src_node is not None else ""
        source_url = src_node.get("url") if src_node is not None else ""
        # Google News puts the headline back in <description>, then the publisher, with
        # &nbsp; between them. Kept as-is, every quote would be the headline twice plus a
        # publisher name, which is not a sentence anyone wrote.
        summary = html.unescape(re.sub(r"<[^>]+>", " ", node.findtext("description") or ""))
        summary = re.sub(r"\s+", " ", summary).strip()
        if _restates(summary, title, source):
            summary = ""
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


# Administrative categories: no information about the business, so they never reach the
# evidence pool. A denylist rather than an allowlist, so a new material category NSE adds
# is not silently dropped.
FILING_SKIP = frozenset(
    {
        "Copy of Newspaper Publication",
        "Trading Window",
        "Shareholders meeting",
        "Amendment to AOA/MOA",
        "ESOP/ESOS/ESPS",
        "Record Date",
        "Allotment of Securities",
        "Disclosure under SEBI Takeover Regulations",
        "Incorporation",
        "Loss of Share Certificates",
        "Issue of Securities",
        "Certificate under SEBI (Depositories and Participants) Regulations, 2018",
        "Change in Director(s)",
        "Change in Management",
        "Spurt in Volume",
    }
)

# Material first: a results or board outcome filing moves a thesis, an investor-meet
# notice does not. Anything unlisted sorts last rather than being thrown away.
FILING_RANK = {
    "Outcome of Board Meeting": 0,
    "Clarification - Financial Results": 0,
    "Financial Results": 0,
    "Press Release": 1,
    "Action(s) taken or orders passed": 2,
    "Credit Rating": 2,
    "Award of Order / Receipt of Order": 2,
    "Bagging/Receiving of orders/contracts": 2,
    "Acquisition": 3,
    "Amalgamation/Merger": 3,
    "Demerger": 3,
    "Sale or disposal": 3,
    "Resignation of Director/KMP/SMP": 3,
    "Appointment": 3,
    "Analysts/Institutional Investor Meet/Con. Call Updates": 4,
    "Updates": 9,
    "General Updates": 9,
}


def _announcements_url(symbol: str, frm: datetime, to: datetime) -> str:
    return ANNOUNCEMENTS.format(
        symbol=urllib.parse.quote(symbol), frm=f"{frm:%d-%m-%Y}", to=f"{to:%d-%m-%Y}"
    )


def _announcements_parser(payload: bytes) -> dict:
    """The material announcements for one company, as citable items.

    The endpoint returns the filing's subject, NSE's own short summary of it and the URL
    of the PDF on the exchange's archive host. The PDF is not read here: a results filing
    runs to tens of megabytes and a request must not be doing that. The frozen bundle
    carries the PDF text, quoted page by page.
    """
    rows = json.loads(payload)
    if not isinstance(rows, list):
        return {"items": []}
    items: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        category = (row.get("desc") or "").strip()
        if category in FILING_SKIP:
            continue
        raw = (row.get("an_dt") or "").strip()
        try:
            filed = datetime.strptime(raw, "%d-%b-%Y %H:%M:%S").date().isoformat()
        except ValueError:
            continue
        title = " ".join((row.get("attchmntText") or "").split())
        url = (row.get("attchmntFile") or "").strip()
        if not title or not url.startswith("http"):
            continue
        items.append(
            {
                "date": filed,
                "title": title[:200],
                "summary": " ".join((row.get("voiceSummary") or "").split()),
                "url": url,
                "category": category,
                "rank": FILING_RANK.get(category, 9),
            }
        )
    items.sort(key=lambda i: (i["rank"], i["date"]), reverse=False)
    kept: list[dict] = []
    for rank in sorted({i["rank"] for i in items}):
        group = [i for i in items if i["rank"] == rank]
        group.sort(key=lambda i: i["date"], reverse=True)
        kept.extend(group)
    return {"items": kept[:ANNOUNCEMENTS_PER_COMPANY]}


def _filing_tasks(universe, today: datetime) -> list[tuple]:
    """The per-company announcement requests, in the shape `LiveAdapter._ensure` takes."""
    frm = today - timedelta(days=ANNOUNCEMENTS_DAYS)
    return [
        (
            f"filings_{symbol}.json",
            "NSE corporate announcements",
            _announcements_url(symbol, frm, today),
            _announcements_parser,
        )
        for symbol, _name, _sector in universe
    ]


def _filing_docs(payload: dict, symbol: str) -> list[dict]:
    """Cached announcements as document fields, ready for `Doc(kind="filing", ...)`."""
    out: list[dict] = []
    for i, item in enumerate(payload.get("items") or [], start=1):
        text = item["title"]
        if item.get("summary") and item["summary"] != item["title"]:
            text = f"{item['title']}. {item['summary']}"
        out.append(
            {
                "doc_id": f"{symbol}-NSE-{i:02d}",
                "date": item["date"],
                "title": item["title"],
                "text": text,
                "company": symbol,
                "url": item.get("url"),
                "fetched_at": payload.get("fetched_at"),
            }
        )
    return out


def _norm_source(name: str) -> str:
    """A publisher name reduced to what identifies it, for trust lookup.

    Google News reports the publisher as it prints it: "Moneycontrol.com",
    "BusinessLine", "CNBC TV18", "The Financial Express". Compared literally against the
    lists below, none of those matched, so a Reuters or Moneycontrol headline was scored
    as untrusted and fell under the evidence floor: a live run produced no cards at all.
    """
    key = (name or "").strip().lower()
    key = re.sub(r"\.(com|in|net|org|co\.in)$", "", key)
    key = re.sub(r"[^a-z0-9]+", " ", key).strip()
    return key[4:] if key.startswith("the ") else key


_HIGH_NORM = {_norm_source(s) for s in HIGH_TRUST}
_MID_NORM = {_norm_source(s) for s in MID_TRUST}


def _flat(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _restates(summary: str, title: str, source: str) -> bool:
    """True when the feed's description is just the headline again, plus the publisher.

    Google News titles already end in " - Publisher", and <description> repeats the
    headline followed by the publisher. Kept, every quote is the headline twice with a
    publisher name after it, which is not a sentence anyone wrote.
    """
    core = summary
    if source:
        cut = core.lower().rfind(source.lower())
        if cut >= 0 and not core[cut + len(source) :].strip(" -\u2013\u2014|:.,"):
            core = core[:cut].strip(" -\u2013\u2014|:.,")
    if not _flat(core):
        return True
    return _flat(core) in _flat(title) or _flat(title).startswith(_flat(core))


def _reliability(source: str) -> float:
    key = _norm_source(source)
    if key in _HIGH_NORM:
        return 0.9
    if key in _MID_NORM:
        return 0.7
    return 0.45
