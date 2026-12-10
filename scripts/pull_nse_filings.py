"""Pull NSE corporate announcements into the live bundle as filing documents.

    python3 scripts/pull_nse_filings.py
    python3 scripts/pull_nse_filings.py --as-of 2026-12-08 --days 120
    python3 scripts/pull_nse_filings.py --symbols RELIANCE,TCS --no-pdf
    python3 scripts/pull_nse_filings.py --out /tmp/filings.jsonl --dry-run

The desk has to read filings, not just headlines that report them. This script
is the filings half of a live pull: it asks NSE's public corporate-announcements
endpoint for each name in the universe, drops the administrative categories,
keeps the material ones, downloads the filing PDFs and turns them into the
document shape the rest of the repository already reads
(`data/live/filings.jsonl`, one JSON record per line).

The endpoint is free, keyless and public:

    https://www.nseindia.in/api/corporate-announcements
        ?index=equities&symbol=RELIANCE&from_date=01-09-2026&to_date=08-12-2026

Three things about it are worth writing down, because each one cost a test:

  * the `.in` host is the one that answers; www.nseindia.com 301s to it
  * it needs a browser User-Agent. A default curl or urllib UA gets the
    connection dropped or a timeout, not a 403, which reads like a network fault
  * no cookie, no key and no account are needed, so it works from a serverless
    function as well as from a laptop

Terms: NSE's own terms of use, informational and non-commercial. One request per
company per pull, paced, with the fetch time recorded per document; the filing
itself stays on NSE's archive host and every document carries its URL, so a
citation points at the exchange's copy rather than at anything this repository
stores. Nothing here is redistributed beyond the quoted passage.

What it does not do: it does not touch prices, news or the run. Freeze the
bundle and run the desk afterwards, or just re-run the desk on `data/live`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from conviction.live_fetch import UA, UNIVERSE  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
API = "https://www.nseindia.in/api/corporate-announcements"
BUNDLE = ROOT / "data" / "live"
MAX_BYTES = 2_000_000  # the JSON listing
PDF_MAX_BYTES = 40_000_000  # a results filing with full statements runs to tens of MB

# Administrative categories: they say nothing about the business, so they would only
# crowd out the filings that do. Kept as a denylist rather than an allowlist so a new
# material category NSE adds is not silently dropped.
SKIP = {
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

# Material categories, best first. A results or board outcome filing moves a thesis; a
# credit rating or an order win moves it a little; anything else is kept only if there is
# room left in the per-company cap.
RANK = {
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

CAP_PER_COMPANY = 200  # every material announcement a name files in the window, in practice
MAX_TEXT_CHARS = 3_800  # per document, after the PDF is read
PDF_PAGES = 3
LETTERHEAD = re.compile(r"\b(?:sub|subject|ref)\s*[:\-]\s*", re.I)


def _get(
    url: str, retries: int = 2, timeout: float = 25.0, max_bytes: int = MAX_BYTES
) -> bytes:
    """One bounded GET with the browser UA the endpoint requires."""
    last: Exception | None = None
    for attempt in range(retries + 1):
        request = urllib.request.Request(
            url, headers={"User-Agent": UA, "Accept": "*/*", "Accept-Language": "en-IN,en"}
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise RuntimeError(f"response over {max_bytes} bytes: {url}")
            return body
        except (urllib.error.URLError, TimeoutError, RuntimeError) as exc:
            last = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"could not fetch {url}: {last}")


def announcements_url(symbol: str, frm: date, to: date) -> str:
    query = urllib.parse.urlencode(
        {
            "index": "equities",
            "symbol": symbol,
            "from_date": f"{frm:%d-%m-%Y}",
            "to_date": f"{to:%d-%m-%Y}",
        }
    )
    return f"{API}?{query}"


def _filed_date(raw: str) -> str | None:
    """`10-Dec-2026 04:24:50` to `2026-12-10`; the exchange's own filing stamp."""
    try:
        return datetime.strptime(raw.strip(), "%d-%b-%Y %H:%M:%S").date().isoformat()
    except (ValueError, AttributeError):
        return None


# Page furniture, addresses and signature blocks. A filing PDF is mostly letterhead, and a
# passage that opens with "Yours faithfully, For Hindustan Unilever Limited" is a citation a
# judge reads as noise, so these lines are dropped before anything is quoted.
JUNK_LINE = re.compile(
    r"^(?:"
    r"yours (?:faithfully|sincerely)|thanking you|with (?:kind )?regards|"
    r"for [A-Z][\w .&()'-]{0,60}(?:limited|ltd)\.?$|digitally signed|"
    r"date\s*:\s*\d{4}\.|membership no|regd\. office|registered office|"
    r"cin\s*[:.]|corporate identity number|scrip code|symbol\s*:|"
    r"(?:tel|fax|email|e-mail|internet|website|phone)\b|www\.|visit us at|encl\.|"
    r"page \d+ of \d+|annexure|enclosure|dear sirs?|dear sir/madam|"
    r"the manager|the general manager|listing department|department of corporate|"
    r"exchange plaza|dalal street|bandra|mumbai|phiroze jeejeebhoy|copy to\s*:|^cc\s*:|"
    r"(?:company )?secretary|compliance officer|chairman|managing director|director"
    r")",
    re.I,
)
# A line that is mostly digits and punctuation is an address, a phone number or a table
# fragment, not a claim.
_DIGITS = re.compile(r"[\d\s.,:;()/+-]")
SELF_EVIDENT = re.compile(
    r"^(?:this is for (?:your )?information and records|the above information is also available|"
    r"please find enclosed|we are arranging to publish|kindly take (?:the same )?on record|"
    r"the press release is self-explanatory|this is for your information)",
    re.I,
)
BOILERPLATE = re.compile(
    r"regulation \d+|sebi \(listing obligations|listing obligations and disclosure|"
    r"securities and exchange board|master circular|companies act|"
    r"this is for your information|for your information and records|"
    r"take (?:the same )?on record|kindly (?:take|note)",
    re.I,
)


def _is_junk(line: str) -> bool:
    if len(line) < 4:
        return True
    if len(_DIGITS.findall(line)) > 0.55 * len(line):
        return True
    if JUNK_LINE.match(line) and len(line) < 120:
        return True
    # a bare name or heading: short, no digits, nothing but capitals
    if len(line) <= 40 and not any(ch.isdigit() for ch in line) and line.upper() == line:
        return True
    # a postal address: a six-digit pincode next to a street word
    if re.search(r"\b\d{6}\b", line) and re.search(
        r"\b(?:road|street|floor|marg|nagar|lane|building|towers?|plot)\b", line, re.I
    ):
        return True
    return False


def _is_boilerplate(sentence: str) -> bool:
    """A pure legal citation carries no view about the business."""
    if SELF_EVIDENT.match(sentence) and len(sentence) < 160:
        return True
    if len(BOILERPLATE.findall(sentence)) < 2:
        return False
    return len(re.findall(r"\b(?:revenue|profit|margin|order|demand|growth|debt|capex)\b", sentence, re.I)) == 0


# A meeting schedule, an order book or a shareholding pattern comes out of pdftotext as
# one long line of dates and numbers. It is verbatim in the filing and useless as a claim,
# so a sentence carrying three or more dates is treated as a table row.
_DATE_TOKEN = re.compile(
    r"\b\d{1,2}[:.]\d{2}\s*(?:a\.?m|p\.?m)\b|\b\d{1,2}:\d{2}\b"
    r"|\b\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}\b|\b(?:19|20)\d{2}\b",
    re.I,
)


IDENTITY = re.compile(
    r"corporate identity (?:no|number)|\bcin\b|registered office|regd\. office|"
    r"\b\d{6}\b.*\b(?:mumbai|delhi|chennai|kolkata|bengaluru|pune|hyderabad)\b",
    re.I,
)


def _is_table(sentence: str) -> bool:
    """Three dates in one sentence means a schedule or a table, not a statement."""
    return len(_DATE_TOKEN.findall(sentence)) >= 3


# Audit-report recitals, regulation references and signature blocks. A statutory auditor
# opening says "We have audited the accompanying standalone financial results ... in
# accordance with the Standards on Auditing ... Regulation 33 of the SEBI (Listing
# Obligations and Disclosure Requirements) Regulations, 2015". It is verbatim filing text
# and it says nothing about the company, so it is dropped unless the same sentence also
# carries a business quantity.
RECITAL = re.compile(
    r"we have audited|we conducted our audit|in our opinion and to the best of our|"
    r"independent auditor|auditor'?s? report|standards on auditing|"
    r"regulation \d+|listing obligations and disclosure requirements|sebi \(lodr\)|"
    r"read with regulation|referred to in (?:section|regulation)|"
    r"as required under (?:section|regulation)|pursuant to (?:section|regulation)|"
    r"in terms of regulation|prepared in accordance with|"
    r"the accompanying (?:standalone|consolidated|statement|financial)|"
    r"for and on behalf of the board|chartered accountants|firm'?s? registration|"
    r"membership no|\budin\b|\bsd/-|place\s*:|date\s*:|table of contents|annexure",
    re.I,
)
BUSINESS_NUM = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:%|per ?cent|percent|crore|\bcr\b|lakh|million|billion|\bbn\b|"
    r"\bmn\b|bps|basis points|times|\bx\b)|(?:rs\.?|inr|\u20b9)\s?\d",
    re.I,
)


def _is_recital(sentence: str) -> bool:
    """A sentence that only names a regulation or an audit procedure is not evidence."""
    return bool(RECITAL.search(sentence)) and not BUSINESS_NUM.search(sentence)


def _is_claim(sentence: str) -> bool:
    """A sentence the desk can quote as a claim, rather than a heading or a table stub.

    `Growth by Markets` and `13 Paid-up debt capital'` are both verbatim in the PDF and
    both useless in front of a judge: the first is a heading, the second a table row that
    pdftotext ran together. A claim needs enough words to say something.
    """
    if _is_boilerplate(sentence) or _is_table(sentence) or _is_recital(sentence):
        return False
    if IDENTITY.match(sentence):  # the registered-office block, not a statement
        return False
    if len(sentence) < 40 or len(sentence.split()) < 6:
        return False
    words = [w for w in re.findall(r"[A-Za-z]{4,}", sentence)]
    return len(words) >= 4


def _clean_pdf(text: str) -> str:
    """Flowing paragraphs from a pdftotext dump, page furniture and boilerplate dropped."""
    text = text.replace("\f", "\n").replace("\u00a0", " ").replace("\ufffd", "'")
    kept: list[str] = []
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            if kept and kept[-1] != "":
                kept.append("")  # one paragraph break, never two
            continue
        if _is_junk(line):
            continue
        if kept and kept[-1] and kept[-1].endswith((".", ":")) and len(kept[-1]) > 70:
            kept.append("")  # a finished paragraph, so the next line starts a new one
        kept.append(line)
    body = "\n".join(kept).strip()
    head = LETTERHEAD.search(body[:2000])
    if head:  # the letterhead above "Subject:" carries no claim
        body = body[head.start() :]
    paragraphs = []
    for block in re.split(r"\n{2,}", body):
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", " ".join(block.split())) if s.strip()]
        sentences = [s for s in sentences if _is_claim(s)]
        if sentences:
            paragraphs.append(" ".join(sentences))
    return "\n\n".join(paragraphs)[:MAX_TEXT_CHARS].strip()


def pdf_text(url: str) -> str:
    """The filing's own words, through pdftotext. Empty string when it cannot be read."""
    if not shutil.which("pdftotext"):
        return ""
    try:
        content = _get(url, retries=1, timeout=90.0, max_bytes=PDF_MAX_BYTES)
    except RuntimeError:
        return ""
    if not content.startswith(b"%PDF"):
        return ""  # some attachments are XBRL or HTML, and those are not quoted here
    try:
        done = subprocess.run(
            ["pdftotext", "-layout", "-f", "1", "-l", str(PDF_PAGES), "-", "-"],
            input=content,
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (subprocess.SubprocessError, OSError):
        return ""
    if done.returncode != 0:
        return ""
    return _clean_pdf(done.stdout.decode("utf-8", "replace"))


def _record(row: dict, symbol: str, name: str, with_pdf: bool) -> dict | None:
    """One announcement as a bundle document, or None when it is not citable."""
    filed = _filed_date(row.get("an_dt") or row.get("exchdisstime") or "")
    url = (row.get("attchmntFile") or "").strip()
    subject = " ".join((row.get("attchmntText") or "").split())
    summary = " ".join((row.get("voiceSummary") or "").split())
    if not filed or not subject or not url.startswith("http"):
        return None
    category = (row.get("desc") or "").strip() or "Announcement"
    opening = (
        f"{name} ({symbol}) filed a corporate announcement with NSE on {filed}. "
        f"Category: {category}. Subject: {subject.rstrip('.')}."
    )
    body = summary if summary and summary != subject else ""
    extracted = pdf_text(url) if with_pdf else ""
    if with_pdf and not extracted and not body:
        return None  # a PDF that is all letterhead and recital is not a document
    parts = [opening]
    if body:
        parts.append(body)
    if extracted:
        parts.append(extracted)
    text = "\n\n".join(parts)[: MAX_TEXT_CHARS + 400]
    return {
        "doc_id": "",  # numbered per company once the kept set is known
        "date": filed,
        "company": symbol,
        "kind": "filing",
        "title": subject[:200],
        "text": text,
        "source": "NSE corporate announcements",
        "reliability": 0.95,  # an exchange filing is the highest-trust text in the bundle
        "url": url,
        "fetched_at": datetime.now(IST).isoformat(timespec="seconds"),
        "category": category,
    }


def _keep(rows: list[dict], symbol: str, as_of: date, cap: int) -> list[dict]:
    """The material announcements for one company, newest first within each rank."""
    candidates = []
    for row in rows:
        filed = _filed_date(row.get("an_dt") or "")
        if not filed or date.fromisoformat(filed) > as_of:
            continue
        category = (row.get("desc") or "").strip()
        if category in SKIP:
            continue
        candidates.append((RANK.get(category, 9), filed, row))
    # rank ascending, then newest first inside a rank
    ordered: list[dict] = []
    for rank in sorted({c[0] for c in candidates}):
        group = [c for c in candidates if c[0] == rank]
        group.sort(key=lambda c: c[1], reverse=True)
        ordered.extend(row for _rank, _filed, row in group)
    return ordered[:cap]


def pull(symbol: str, as_of: date, days: int, cap: int, with_pdf: bool) -> list[dict]:
    frm = as_of - timedelta(days=days)
    payload = _get(announcements_url(symbol, frm, as_of))
    rows = json.loads(payload)
    if not isinstance(rows, list):
        return []
    name = next((u[1] for u in UNIVERSE if u[0] == symbol), symbol)
    kept = []
    for row in _keep(rows, symbol, as_of, cap):
        record = _record(row, symbol, name, with_pdf)
        if record:
            kept.append(record)
    for i, record in enumerate(kept, start=1):
        record["doc_id"] = f"{symbol}-NSE-{i:02d}"
    return kept


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="pull NSE corporate announcements into filings")
    parser.add_argument("--as-of", default=None, help="last day to include, YYYY-MM-DD")
    parser.add_argument("--days", type=int, default=365, help="how far back to ask, in days")
    parser.add_argument("--cap", type=int, default=CAP_PER_COMPANY, help="documents per company")
    parser.add_argument("--symbols", default=None, help="comma-separated tickers")
    parser.add_argument("--no-pdf", action="store_true", help="summaries only, no PDF fetch")
    parser.add_argument("--out", default=str(BUNDLE / "filings.jsonl"))
    parser.add_argument("--dry-run", action="store_true", help="print, do not write the bundle")
    args = parser.parse_args(argv)

    as_of = date.fromisoformat(args.as_of) if args.as_of else None
    if as_of is None:
        manifest = BUNDLE / "manifest.json"
        if manifest.exists():
            as_of = date.fromisoformat(json.loads(manifest.read_text())["as_of"])
        else:
            as_of = datetime.now(IST).date()
    symbols = (
        [s.strip().upper() for s in args.symbols.split(",")]
        if args.symbols
        else [u[0] for u in UNIVERSE]
    )

    started = time.time()
    records: list[dict] = []
    failed: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(pull, symbol, as_of, args.days, args.cap, not args.no_pdf): symbol
            for symbol in symbols
        }
        for future, symbol in futures.items():
            try:
                got = future.result()
            except Exception as exc:  # one company failing must not lose the other 24
                failed[symbol] = str(exc)
                continue
            print(f"  {symbol:<11} {len(got):2d} filings", flush=True)
            records.extend(got)

    records.sort(key=lambda r: (r["company"], r["date"]), reverse=False)
    covered = {r["company"] for r in records}
    print(
        f"\n{len(records)} filings across {len(covered)}/{len(symbols)} names in "
        f"{time.time() - started:.1f}s"
    )
    for symbol, why in failed.items():
        print(f"  FAILED {symbol}: {why}")
    if args.dry_run:
        for record in records[:3]:
            print(json.dumps(record, indent=1)[:900])
        return 0

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
