"""One adapter, many dataset shapes.

The organisers' dataset is not out yet. Everything downstream talks to
`DataAdapter`, so the real bundle drops in by pointing --dataset at it. The
JSON/CSV layout used by the stub is documented in data/stub/README.md.
"""
from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional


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

    # convenience
    def docs_for(self, kind: str) -> List[Doc]:
        return [d for d in self.docs() if d.kind == kind]


def _read_csv(path: str) -> List[Dict[str, str]]:
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _read_jsonl(path: str) -> List[Dict]:
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


class JsonDatasetAdapter(DataAdapter):
    """Reads a directory bundle.

    Expected (any subset; missing pieces degrade gracefully):
      manifest.json            {"as_of": "...", "index_code": "...", "companies": [...]}
      companies.json           [{"code": "A17", "sector": "Financials"}]
      prices.csv               long format: date,code,open,high,low,close,volume
      index.csv                date,open,high,low,close,volume
      filings.jsonl            {"doc_id","date","company","title","text","source"}
      news.jsonl               {"doc_id","date","title","text","source","reliability"}
      social.jsonl             {"post_id","date","author","text","followers","likes"}
      macro.jsonl              {"event_id","date","title","text","reliability"}
    """

    def __init__(self, root: str):
        self.root = root
        self._manifest = self._load_manifest()
        self._companies: Optional[List[str]] = None
        self._sectors: Optional[Dict[str, str]] = None
        self._prices: Optional[Dict[str, List[PriceRow]]] = None
        self._index: Optional[List[PriceRow]] = None
        self._docs: Optional[List[Doc]] = None

    def _load_manifest(self) -> Dict:
        path = os.path.join(self.root, "manifest.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        return {}

    def manifest(self) -> Dict:
        return dict(self._manifest)

    def as_of(self) -> str:
        if self._manifest.get("as_of"):
            return self._manifest["as_of"]
        rows = _read_csv(os.path.join(self.root, "prices.csv"))
        return max((r["date"] for r in rows), default="")

    def companies(self) -> List[str]:
        if self._companies is not None:
            return self._companies
        meta = os.path.join(self.root, "companies.json")
        codes: List[str] = []
        if os.path.exists(meta):
            with open(meta, encoding="utf-8") as fh:
                codes = [c["code"] for c in json.load(fh)]
        if not codes:
            codes = sorted({r["code"] for r in _read_csv(os.path.join(self.root, "prices.csv"))})
        if not codes:
            codes = list(self._manifest.get("companies", []))
        self._companies = codes
        return codes

    def sectors(self) -> Dict[str, str]:
        if self._sectors is not None:
            return self._sectors
        out: Dict[str, str] = {}
        meta = os.path.join(self.root, "companies.json")
        if os.path.exists(meta):
            with open(meta, encoding="utf-8") as fh:
                for c in json.load(fh):
                    out[c["code"]] = c.get("sector", "Unclassified")
        for code in self.companies():
            out.setdefault(code, "Unclassified")
        self._sectors = out
        return out

    def _load_prices(self) -> None:
        if self._prices is not None:
            return
        by_code: Dict[str, List[PriceRow]] = {c: [] for c in self.companies()}
        for r in _read_csv(os.path.join(self.root, "prices.csv")):
            code = r.get("code")
            if code not in by_code:
                continue
            by_code[code].append(PriceRow(
                date=r["date"], open=float(r["open"]), high=float(r["high"]),
                low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"])))
        for rows in by_code.values():
            rows.sort(key=lambda p: p.date)
        self._prices = by_code
        self._index = sorted(
            (PriceRow(date=r["date"], open=float(r["open"]), high=float(r["high"]),
                      low=float(r["low"]), close=float(r["close"]), volume=float(r["volume"]))
             for r in _read_csv(os.path.join(self.root, "index.csv"))),
            key=lambda p: p.date)

    def prices(self, code: str) -> List[PriceRow]:
        self._load_prices()
        assert self._prices is not None
        return self._prices.get(code, [])

    def index(self) -> List[PriceRow]:
        self._load_prices()
        return self._index or []

    def docs(self) -> List[Doc]:
        if self._docs is not None:
            return self._docs
        docs: List[Doc] = []
        for f in _read_jsonl(os.path.join(self.root, "filings.jsonl")):
            docs.append(Doc(doc_id=f.get("doc_id", ""), date=f.get("date", ""), kind="filing",
                            source=f.get("source", "filing"), title=f.get("title", ""),
                            text=f.get("text", ""), reliability=float(f.get("reliability", 0.95)),
                            company=f.get("company")))
        for n in _read_jsonl(os.path.join(self.root, "news.jsonl")):
            docs.append(Doc(doc_id=n.get("doc_id", ""), date=n.get("date", ""), kind="news",
                            source=n.get("source", "news"), title=n.get("title", ""),
                            text=n.get("text", ""), reliability=float(n.get("reliability", 0.65)),
                            company=n.get("company")))
        for s in _read_jsonl(os.path.join(self.root, "social.jsonl")):
            docs.append(Doc(doc_id=s.get("post_id", ""), date=s.get("date", ""), kind="social",
                            source=s.get("source", "social"), title="",
                            text=s.get("text", ""),
                            reliability=float(s.get("reliability", 0.30)),
                            company=s.get("company"), author=s.get("author"),
                            extra={"followers": s.get("followers", 0), "likes": s.get("likes", 0)}))
        for m in _read_jsonl(os.path.join(self.root, "macro.jsonl")):
            docs.append(Doc(doc_id=m.get("event_id", ""), date=m.get("date", ""), kind="macro",
                            source=m.get("source", "macro"), title=m.get("title", ""),
                            text=m.get("text", ""), reliability=float(m.get("reliability", 0.9))))
        docs.sort(key=lambda d: (d.date, d.doc_id))
        self._docs = docs
        return docs


def load_dataset(root: str) -> DataAdapter:
    return JsonDatasetAdapter(root)
