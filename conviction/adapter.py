"""One adapter, many dataset shapes.

The organisers' bundle is not published yet, so this module is written to be
the only thing that changes when it arrives: it resolves a bundle directory,
accepts the file layouts a market dump usually arrives in, and fails loudly
with a message that names what it looked for and what it found.

Supported layouts (any of these, per file type):

    <root>/manifest.json            optional: {"as_of", "index_code", "companies"}
    <root>/companies.json           [{"code": "A17", "sector": "Financials"}]
    <root>/prices.csv               long format: date,code,open,high,low,close,volume
    <root>/prices.json              [{"date","code","open",...}]
    <root>/prices/<CODE>.csv        one file per company
    <root>/index.csv                date,open,high,low,close,volume
    <root>/filings.jsonl | .json    {"doc_id","date","company","title","text","source","reliability"}
    <root>/news.jsonl | .json       same shape
    <root>/social.jsonl | .json     {"post_id","date","author","company","text","followers","likes"}
    <root>/macro.jsonl | .json      {"event_id","date","title","text"}

The same files are also looked for one level down in `<root>/data/`.
Column headers are matched case-insensitively, so `Close` and `close` both work.
"""
from __future__ import annotations

import csv
import glob
import json
import sys
import os
import pathlib
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional


class DatasetError(RuntimeError):
    """Raised when a bundle cannot be read. The message says what to fix."""


@dataclass
class PriceRow:
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class Doc:
    doc_id: str
    date: str
    kind: str            # filing | news | social | macro
    source: str
    title: str
    text: str
    reliability: float = 0.6
    company: Optional[str] = None
    author: Optional[str] = None
    url: Optional[str] = None            # where the text came from, per item
    fetched_at: Optional[str] = None     # when we pulled it
    extra: Dict = field(default_factory=dict)


class DataAdapter:
    """Read-only view over a frozen market bundle."""

    def manifest(self) -> Dict: raise NotImplementedError
    def companies(self) -> List[str]: raise NotImplementedError
    def sectors(self) -> Dict[str, str]: raise NotImplementedError
    def prices(self, code: str) -> List[PriceRow]: raise NotImplementedError
    def index(self) -> List[PriceRow]: raise NotImplementedError
    def docs(self) -> List[Doc]: raise NotImplementedError
    def as_of(self) -> str: raise NotImplementedError
    def report(self) -> Dict: raise NotImplementedError

    def docs_for(self, kind: str) -> List[Doc]:
        return [d for d in self.docs() if d.kind == kind]


def _norm_row(row: Dict[str, str]) -> Dict[str, str]:
    return {str(k).strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items()}


def _read_csv(path: str) -> List[Dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return [_norm_row(r) for r in csv.DictReader(fh)]


def _read_records(path: str) -> List[Dict]:
    """Read .jsonl, or .json holding a list (or a dict with a list under a common key)."""
    if path.endswith(".jsonl"):
        out = []
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out
    with open(path, encoding="utf-8") as fh:
        payload = json.load(fh)
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("items", "records", "data", "documents", "results"):
            if isinstance(payload.get(key), list):
                return payload[key]
        return [payload]
    raise DatasetError(f"{path}: expected a list of records, found {type(payload).__name__}")


def _find(base: str, names: Iterable[str]) -> Optional[str]:
    for name in names:
        path = os.path.join(base, name)
        if os.path.exists(path):
            return path
    return None


def _resolve_base(root: str) -> str:
    """Accept the bundle itself or a wrapper folder that contains data/."""
    if not os.path.isdir(root):
        raise DatasetError(
            f"dataset directory not found: {root}. Pass the folder that holds the bundle "
            f"(it should contain prices.csv or prices/, filings, news and social files).")
    markers = ("prices.csv", "prices.json", "prices", "manifest.json", "companies.json",
               "filings.jsonl", "filings.json")
    if any(os.path.exists(os.path.join(root, m)) for m in markers):
        return root
    for nested in ("data", "dataset", "bundle"):
        candidate = os.path.join(root, nested)
        if os.path.isdir(candidate) and any(os.path.exists(os.path.join(candidate, m)) for m in markers):
            return candidate
    return root


def _safe_root(root: str) -> str:
    """Resolve a dataset path and refuse one that is not a directory.

    No request can influence this path: it comes from the command line or from
    `CONVICTION_DATASET`. So the job here is not to sanitise a stranger's string but
    to fail loudly on a wrong one. A path that is not a bundle fails at `validate()`
    with a message naming what it looked for, which is the useful error.
    """
    if not root or not root.strip():
        raise DatasetError("dataset path is empty")
    resolved = os.path.abspath(root)
    if not os.path.isdir(resolved):
        raise DatasetError(f"dataset directory not found: {resolved}")
    return resolved


class JsonDatasetAdapter(DataAdapter):
    def __init__(self, root: str):
        self.root = _safe_root(root)
        self.base = _resolve_base(self.root)
        self._manifest = self._load_manifest()
        self._companies: Optional[List[str]] = None
        self._sectors: Optional[Dict[str, str]] = None
        self._prices: Optional[Dict[str, List[PriceRow]]] = None
        self._index: Optional[List[PriceRow]] = None
        self._docs: Optional[List[Doc]] = None
        self.warnings: List[str] = []

    # ---- manifest / identity -------------------------------------------------
    def _load_manifest(self) -> Dict:
        path = _find(self.base, ("manifest.json",))
        if not path:
            return {}
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def manifest(self) -> Dict:
        return dict(self._manifest)

    def as_of(self) -> str:
        if self._manifest.get("as_of"):
            return self._manifest["as_of"]
        dates = [r.date for code in self.companies() for r in self.prices(code)]
        return max(dates, default="")

    # ---- companies -----------------------------------------------------------
    def companies(self) -> List[str]:
        if self._companies is not None:
            return self._companies
        codes: List[str] = []
        meta = _find(self.base, ("companies.json",))
        if meta:
            records = _read_records(meta)
            codes = [str(r.get("code") or r.get("company") or r.get("ticker")).strip()
                     for r in records if (r.get("code") or r.get("company") or r.get("ticker"))]
        if not codes:
            codes = sorted({r["code"] for r in self._price_rows() if r.get("code")})
        if not codes:
            codes = list(self._manifest.get("companies", []))
        if not codes:
            for path in glob.glob(os.path.join(self.base, "prices", "*.csv")):
                codes.append(os.path.splitext(os.path.basename(path))[0])
        self._companies = codes
        return codes

    def sectors(self) -> Dict[str, str]:
        if self._sectors is not None:
            return self._sectors
        out: Dict[str, str] = {}
        meta = _find(self.base, ("companies.json",))
        if meta:
            for r in _read_records(meta):
                code = str(r.get("code") or r.get("company") or r.get("ticker") or "").strip()
                if code:
                    out[code] = r.get("sector") or r.get("industry") or "Unclassified"
        for code in self.companies():
            out.setdefault(code, "Unclassified")
        if all(v == "Unclassified" for v in out.values()) and out:
            self.warnings.append("no sector column found in companies.json: sector caps will treat every name as one sector")
        self._sectors = out
        return out

    # ---- prices --------------------------------------------------------------
    def _price_rows(self) -> List[Dict]:
        path = _find(self.base, ("prices.csv", "data/prices.csv", "prices.json", "data/prices.json"))
        if path:
            if path.endswith(".csv"):
                return _read_csv(path)
            return [_norm_row({k: v for k, v in r.items()}) for r in _read_records(path)]
        rows: List[Dict] = []
        for f in sorted(glob.glob(os.path.join(self.base, "prices", "*.csv"))):
            code = os.path.splitext(os.path.basename(f))[0]
            for r in _read_csv(f):
                r.setdefault("code", code)
                rows.append(r)
        return rows

    @staticmethod
    def _row(r: Dict) -> PriceRow:
        try:
            return PriceRow(date=str(r["date"])[:10], open=float(r["open"]), high=float(r["high"]),
                            low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise DatasetError(
                f"price row is missing a required column ({exc}). Expected "
                f"date,code,open,high,low,close,volume; found keys {sorted(r)[:10]}") from exc

    def _load_prices(self) -> None:
        if self._prices is not None:
            return
        by_code: Dict[str, List[PriceRow]] = {c: [] for c in self.companies()}
        for r in self._price_rows():
            code = str(r.get("code") or "").strip()
            if code not in by_code:
                continue
            by_code[code].append(self._row(r))
        for rows in by_code.values():
            rows.sort(key=lambda p: p.date)
        self._prices = by_code
        idx_path = _find(self.base, ("index.csv", "data/index.csv", "index.json"))
        if idx_path:
            if idx_path.endswith(".csv"):
                self._index = sorted((self._row({**r, "code": "IDX"}) for r in _read_csv(idx_path)),
                                     key=lambda p: p.date)
            else:
                self._index = sorted((self._row({**{k: v for k, v in r.items()}, "code": "IDX"})
                                      for r in _read_records(idx_path)), key=lambda p: p.date)
        else:
            self._index = []
            self.warnings.append("no index series found: relative strength and the forecast's benchmark "
                                 "will fall back to an equal-weighted average of the companies")

    def prices(self, code: str) -> List[PriceRow]:
        self._load_prices()
        assert self._prices is not None
        return self._prices.get(code, [])

    def index(self) -> List[PriceRow]:
        self._load_prices()
        if self._index:
            return self._index
        # fall back to an equal-weighted synthetic benchmark
        series = [rows for rows in (self._prices or {}).values() if rows]
        if not series:
            return []
        n = min(len(rows) for rows in series)
        out = []
        for i in range(n):
            level = sum(rows[i].close / rows[0].close for rows in series) / len(series) * 1000
            out.append(PriceRow(date=series[0][i].date, open=level, high=level, low=level,
                                close=level, volume=0.0))
        return out

    # ---- documents -----------------------------------------------------------
    def _doc_file(self, stem: str) -> Optional[str]:
        return _find(self.base, (f"{stem}.jsonl", f"{stem}.json", f"data/{stem}.jsonl", f"data/{stem}.json"))

    def docs(self) -> List[Doc]:
        if self._docs is not None:
            return self._docs
        docs: List[Doc] = []
        filing_path = self._doc_file("filings")
        if filing_path:
            for f in _read_records(filing_path):
                docs.append(Doc(doc_id=str(f.get("doc_id") or f.get("id") or f"filing-{len(docs)}"),
                                date=str(f.get("date", ""))[:19], kind="filing",
                                source=f.get("source", "filing"), title=f.get("title", ""),
                                text=f.get("text") or f.get("body") or "",
                                reliability=float(f.get("reliability", 0.95)),
                                company=f.get("company")))
        else:
            self.warnings.append("no filings file found: the desk will have price evidence only")
        news_path = self._doc_file("news")
        if news_path:
            for n in _read_records(news_path):
                docs.append(Doc(doc_id=str(n.get("doc_id") or n.get("id") or f"news-{len(docs)}"),
                                date=str(n.get("date", ""))[:19], kind="news",
                                source=n.get("source", "news"), title=n.get("title", ""),
                                text=n.get("text") or n.get("body") or "",
                                reliability=float(n.get("reliability", 0.65)),
                                company=n.get("company")))
        social_path = self._doc_file("social")
        if social_path:
            for s in _read_records(social_path):
                docs.append(Doc(doc_id=str(s.get("post_id") or s.get("doc_id") or s.get("id") or f"post-{len(docs)}"),
                                date=str(s.get("date", ""))[:19], kind="social",
                                source=s.get("source", "social"), title=s.get("title", ""),
                                text=s.get("text") or s.get("body") or "",
                                reliability=float(s.get("reliability", 0.30)),
                                company=s.get("company"), author=s.get("author"),
                                extra={"followers": s.get("followers", 0), "likes": s.get("likes", 0)}))
        macro_path = self._doc_file("macro")
        if macro_path:
            for m in _read_records(macro_path):
                docs.append(Doc(doc_id=str(m.get("event_id") or m.get("doc_id") or f"macro-{len(docs)}"),
                                date=str(m.get("date", ""))[:19], kind="macro",
                                source=m.get("source", "macro"), title=m.get("title", ""),
                                text=m.get("text") or m.get("body") or "",
                                reliability=float(m.get("reliability", 0.9))))
        docs.sort(key=lambda d: (d.date, d.doc_id))
        self._docs = docs
        return docs

    # ---- self-check ----------------------------------------------------------
    def report(self) -> Dict:
        companies = self.companies()
        sessions = {c: len(self.prices(c)) for c in companies}
        index_rows = len(self.index())
        docs = self.docs()
        kinds: Dict[str, int] = {}
        for d in docs:
            kinds[d.kind] = kinds.get(d.kind, 0) + 1
        dates = sorted({r.date for c in companies for r in self.prices(c)})
        coverage = len({d.company for d in docs if d.company and d.kind == "filing"})
        return {
            "root": self.root,
            "base_directory": self.base,
            "manifest": self.manifest(),
            "as_of": self.as_of(),
            "companies": len(companies),
            "sectors": sorted(set(self.sectors().values())),
            "sessions": {"min": min(sessions.values()) if sessions else 0,
                         "max": max(sessions.values()) if sessions else 0,
                         "first": dates[0] if dates else None,
                         "last": dates[-1] if dates else None},
            "index_rows": index_rows,
            "documents": kinds,
            "filing_coverage": f"{coverage}/{len(companies)}",
            "warnings": self.warnings,
        }

    def validate(self) -> None:
        """Raise DatasetError with a fixable message when the bundle is unusable."""
        problems: List[str] = []
        if not self.companies():
            problems.append("no companies found (looked for companies.json, a code column in prices, "
                            "prices/<CODE>.csv, or a companies list in manifest.json)")
        thin = [c for c in self.companies() if len(self.prices(c)) < 65]
        if self.companies() and len(thin) == len(self.companies()):
            problems.append("every company has fewer than 65 price rows, which is not enough for a "
                            "60-session volatility estimate")
        if not self.index():
            problems.append("no index series and no usable price history to build a benchmark from")
        if not self.docs():
            problems.append("no documents found (looked for filings, news, social and macro .jsonl or .json)")
        if problems:
            raise DatasetError(
                "this dataset bundle cannot be read:\n  - " + "\n  - ".join(problems) +
                f"\nlooked in {self.base}\nExpected files and their columns are documented in "
                "data/stub/README.md; if the organisers use different names, only conviction/adapter.py changes.")


def load_dataset(root: str, validate: bool = True, refresh: bool = False) -> DataAdapter:
    """`live` is the 25-name NSE adapter, `live5` five large caps; anything else is a bundle directory.

    A live fetch that fails (rate limit, network) falls back to the stub bundle, loudly: the
    reason goes to stderr and into the adapter's warnings, so no run passes stub data off as live.
    """
    if root in ("live", "live-nse", "live5"):
        from .live import FIVE, load_live
        try:
            adapter = load_live(refresh=refresh, symbols=FIVE if root == "live5" else None,
                                deadline_seconds=90 if root == "live5" else None)
            if validate:
                adapter.validate()
            return adapter
        except RuntimeError as exc:
            if root != "live5":
                raise
            print(f"live fetch failed, using the stub bundle instead: {exc}", file=sys.stderr)
            fallback = JsonDatasetAdapter("data/stub")
            fallback.warnings.append(f"LIVE FETCH FAILED, this is the STUB bundle, not live data: {exc}")
            return fallback
    adapter = JsonDatasetAdapter(root)
    if validate:
        adapter.validate()
    return adapter
