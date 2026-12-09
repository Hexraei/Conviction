"""The desk: one research agent, three debating agents, one judge.

None of them can assert anything without an evidence card, and a card only
exists because a passage of the supplied dataset was retrieved, quoted and
verified. The judge cannot upgrade a claim the verifier refused.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from .adapter import DataAdapter, PriceRow
from .config import BUDGET, EVIDENCE
from .corpus import Corpus, split_sentences  # Corpus used for optional model phrasing
from .manipulation import NEGATIVE_WORDS, POSITIVE_WORDS
from .providers import Provider, TokenLedger

try:
    from . import agent_llm
except ImportError:
    agent_llm = None  # type: ignore

TOPIC_QUERIES = [
    ("revenue growth", "revenue growth demand"),
    ("margins", "operating margin profitability"),
    ("order book", "order book pipeline capacity"),
    ("guidance", "management guidance outlook"),
    ("risks", "risk factors litigation probe recall"),
    ("balance sheet", "debt leverage cash flow"),
]


@dataclass
class AgentRuntime:
    provider: Optional[Provider] = None
    corpus: Optional[Corpus] = None
    ledger: Optional[TokenLedger] = None
    out_dir: Optional[str] = None


@dataclass
class EvidenceCard:
    card_id: str
    company: str
    doc_id: str
    passage_id: str
    date: str
    source: str
    kind: str
    reliability: float
    quote: str
    span: Tuple[int, int]
    signal: float
    topic: str
    source_url: Optional[str] = None
    fetched_at: Optional[str] = None

    def to_dict(self) -> Dict:
        return {"card_id": self.card_id, "company": self.company, "doc_id": self.doc_id,
                "source_url": self.source_url, "fetched_at": self.fetched_at,
                "passage_id": self.passage_id, "date": self.date, "source": self.source,
                "kind": self.kind, "reliability": round(self.reliability, 2),
                "quote": self.quote, "span": list(self.span),
                "signal": round(self.signal, 2), "topic": self.topic}


@dataclass
class PriceStats:
    last_close: float = 0.0
    momentum_20: float = 0.0
    momentum_60: float = 0.0
    momentum_120: float = 0.0
    vol_60: float = 0.0
    drawdown_120: float = 0.0
    rel_strength_20: float = 0.0
    volume_trend: float = 0.0
    avg_turnover: float = 0.0

    def to_dict(self) -> Dict:
        return {k: round(v, 4) for k, v in self.__dict__.items()}


@dataclass
class EvidencePack:
    company: str
    sector: str
    stats: PriceStats
    cards: List[EvidenceCard] = field(default_factory=list)
    blocked_claims: List[Dict] = field(default_factory=list)
    note: str = ""


def _pct(a: float, b: float) -> float:
    return (a / b - 1.0) if b else 0.0


def price_stats(rows: Sequence[PriceRow], index: Sequence[PriceRow]) -> PriceStats:
    if len(rows) < 65:
        return PriceStats(last_close=rows[-1].close if rows else 0.0)
    closes = [r.close for r in rows]
    idx = {r.date: r.close for r in index}

    def window_momentum(n: int) -> float:
        return _pct(closes[-1], closes[-1 - n]) if len(closes) > n else 0.0

    rets = [_pct(closes[i], closes[i - 1]) for i in range(len(closes) - 60, len(closes))]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / max(len(rets) - 1, 1)
    vol = math.sqrt(var) * math.sqrt(252)
    window = closes[-120:]
    peak = max(window)
    drawdown = _pct(window[-1], peak)
    idx20 = 0.0
    if index:
        idx_closes = [r.close for r in index]
        if len(idx_closes) > 20:
            idx20 = _pct(idx_closes[-1], idx_closes[-21])
    vols = [r.volume for r in rows]
    v20 = sum(vols[-20:]) / 20
    v60 = sum(vols[-60:]) / 60
    turnover = sum(r.close * r.volume for r in rows[-20:]) / 20
    m120 = window_momentum(120) if len(closes) > 120 else window_momentum(60)
    return PriceStats(last_close=closes[-1], momentum_20=window_momentum(20),
                      momentum_60=window_momentum(60), momentum_120=m120, vol_60=vol,
                      drawdown_120=drawdown, rel_strength_20=window_momentum(20) - idx20,
                      volume_trend=(v20 / v60 - 1.0) if v60 else 0.0, avg_turnover=turnover)


def _polarity(sentence: str) -> float:
    toks = set(re.findall(r"[a-z]+", sentence.lower()))
    pos = len(toks & POSITIVE_WORDS)
    neg = len(toks & NEGATIVE_WORDS)
    # A falling number is the news; the verb around it is grammar. "Revenue grew
    # -0.8%" is a decline, so a negative percentage decides the direction on its own.
    if re.search(r"-\s?\d+(\.\d+)?\s?%", sentence):
        return -1.0
    if pos == neg:
        return 0.0
    return (pos - neg) / max(pos + neg, 1)


def _recency_weight(date: str, as_of: str, half_life: float) -> float:
    try:
        d0 = datetime.strptime(date[:10], "%Y-%m-%d")
        d1 = datetime.strptime(as_of[:10], "%Y-%m-%d")
    except ValueError:
        return 0.5
    age = max((d1 - d0).days, 0)
    return 0.5 ** (age / half_life)


class ResearchAgent:
    """Reads filings, prices, news and sentiment; emits cited evidence cards."""

    def __init__(self, corpus: Corpus, adapter: DataAdapter, ledger: TokenLedger):
        self.corpus = corpus
        self.adapter = adapter
        self.ledger = ledger

    def run(self, company: str, as_of: str) -> EvidencePack:
        sector = self.adapter.sectors().get(company, "Unclassified")
        stats = price_stats(self.adapter.prices(company), self.adapter.index())
        cards: List[EvidenceCard] = []
        seen_sentences: set = set()
        for topic, query in TOPIC_QUERIES:
            hits = self.corpus.retrieve(query, k=EVIDENCE["per_query"], company=company,
                                       min_reliability=EVIDENCE["min_reliability"])
            for passage, score in hits:
                for sent in split_sentences(passage.text):
                    key = (passage.doc_id, sent.text[:60])
                    if key in seen_sentences:
                        continue
                    sig = _polarity(sent.text)
                    has_number = bool(re.search(r"\d", sent.text))
                    if sig == 0.0 and not has_number:
                        continue
                    if not (set(re.findall(r"[a-z]+", sent.text.lower())) &
                            set(query.split())):
                        continue
                    seen_sentences.add(key)
                    weight = _recency_weight(passage.date, as_of, EVIDENCE["recency_half_life_days"])
                    strength = (sig + (0.35 if has_number else 0.0)) * passage.reliability * (0.5 + weight)
                    cards.append(EvidenceCard(
                        card_id=f"{passage.passage_id}-{len(cards):02d}", company=company,
                        doc_id=passage.doc_id, passage_id=passage.passage_id, date=passage.date,
                        source=passage.source, kind=passage.kind, reliability=passage.reliability,
                        quote=sent.text, span=(sent.start, sent.end), signal=sig,
                        topic=topic, source_url=passage.source_url,
                        fetched_at=passage.fetched_at))
                    if len(cards) >= EVIDENCE["top_k"] * len(TOPIC_QUERIES):
                        break
        cards.sort(key=lambda c: -abs(c.signal) * c.reliability)
        cards = cards[:BUDGET["max_evidence_cards"]]
        self.ledger.spend(sum(len(c.quote) // 4 for c in cards))
        return EvidencePack(company=company, sector=sector, stats=stats, cards=cards)


@dataclass
class Argument:
    agent: str
    stance: str
    text: str
    card_ids: List[str]
    strength: float
    # how this side answered the other side's strongest point, when a debate ran
    answers: Optional[Dict] = None

    def to_dict(self) -> Dict:
        out = {"agent": self.agent, "stance": self.stance, "text": self.text,
               "card_ids": self.card_ids, "strength": round(self.strength, 3)}
        if self.answers:
            out["answers"] = self.answers
        return out


class BullAgent:
    name = "bull"

    def argue(self, pack: EvidencePack, runtime: Optional[AgentRuntime] = None) -> Argument:
        picks = [c for c in pack.cards if c.signal > 0][:3]
        if not picks:
            return Argument(self.name, "no_case",
                            "No positive evidence survived screening for this name.", [], 0.0)
        strength = sum(c.signal * c.reliability for c in picks)
        rt = runtime or AgentRuntime()
        if rt.provider and rt.corpus and rt.ledger and agent_llm:
            phrased = agent_llm.phrase_from_cards(
                "bull_constructive", "constructive", picks, pack, rt.provider, rt.corpus,
                rt.ledger, rt.out_dir)
            if phrased:
                text, card_ids, _, _ = phrased
                return Argument(self.name, "constructive", text, card_ids, strength)
        text = " ".join(f"{c.quote} [{c.passage_id}]" for c in picks)
        return Argument(self.name, "constructive", text, [c.card_id for c in picks], strength)


class BearAgent:
    name = "bear"

    def argue(self, pack: EvidencePack, runtime: Optional[AgentRuntime] = None) -> Argument:
        picks = [c for c in pack.cards if c.signal < 0][:3]
        if not picks:
            return Argument(self.name, "no_case",
                            "No negative evidence survived screening for this name.", [], 0.0)
        strength = sum(-c.signal * c.reliability for c in picks)
        rt = runtime or AgentRuntime()
        if rt.provider and rt.corpus and rt.ledger and agent_llm:
            phrased = agent_llm.phrase_from_cards(
                "bear_cautious", "cautious", picks, pack, rt.provider, rt.corpus, rt.ledger, rt.out_dir)
            if phrased:
                text, card_ids, _, _ = phrased
                return Argument(self.name, "cautious", text, card_ids, strength)
        text = " ".join(f"{c.quote} [{c.passage_id}]" for c in picks)
        return Argument(self.name, "cautious", text, [c.card_id for c in picks], strength)


class RiskAgent:
    """Argues from price behaviour and the absence of evidence, not from news tone."""

    name = "risk"

    def argue(self, pack: EvidencePack, runtime: Optional[AgentRuntime] = None) -> Argument:
        s = pack.stats
        points = []
        if s.vol_60 > 0.45:
            points.append(f"realised volatility of {s.vol_60:.0%} annualised")
        if s.drawdown_120 < -0.20:
            points.append(f"{s.drawdown_120:.0%} off its 120-day peak")
        if s.volume_trend < -0.25:
            points.append(f"traded volume down {abs(s.volume_trend):.0%} against its 60-day average")
        if s.avg_turnover and s.avg_turnover < 5_000_000:
            points.append("thin turnover, so a paper exit would not be a real exit")
        if not pack.cards:
            points.append("no usable filing evidence at all")
        if not points:
            return Argument(self.name, "contained", "No risk flag crossed its threshold.", [], 0.0)
        text = "Risk flags: " + "; ".join(points) + "."
        strength = 0.4 * len(points)
        return Argument(self.name, "cautious", text, [], strength)


@dataclass
class Thesis:
    company: str
    sector: str
    stance: str
    probability: float
    horizon_days: int
    drivers: List[Dict]
    dissent: List[Dict]
    arguments: List[Dict]
    evidence_score: float
    feature_score: float

    def to_dict(self) -> Dict:
        return {"company": self.company, "sector": self.sector, "stance": self.stance,
                "probability": round(self.probability, 4), "horizon_days": self.horizon_days,
                "drivers": self.drivers, "dissent": self.dissent, "arguments": self.arguments,
                "evidence_score": round(self.evidence_score, 4),
                "feature_score": round(self.feature_score, 4)}


class JudgeAgent:
    """Weighs the debate and forms the thesis. Cannot raise a claim's grounding."""

    name = "judge"

    def decide(self, pack: EvidencePack, arguments: Sequence[Argument],
               probability: float, horizon: int, runtime: Optional[AgentRuntime] = None) -> Thesis:
        bull = next((a for a in arguments if a.agent == "bull"), None)
        bear = next((a for a in arguments if a.agent == "bear"), None)
        risk = next((a for a in arguments if a.agent == "risk"), None)
        balance = ((bull.strength if bull else 0.0) - (bear.strength if bear else 0.0)
                   - 0.3 * (risk.strength if risk else 0.0))
        if probability >= 0.58:
            stance = "constructive"
        elif probability <= 0.42:
            stance = "cautious"
        else:
            stance = "neutral"
        drivers = []
        for card in pack.cards[:6]:
            if card.signal == 0 and not re.search(r"\d", card.quote):
                continue
            drivers.append({"claim": card.quote, "doc_id": card.doc_id,
                            "passage_id": card.passage_id, "topic": card.topic,
                            "signal": round(card.signal, 2),
                            "source_reliability": round(card.reliability, 2),
                            "source_url": card.source_url, "fetched_at": card.fetched_at})
        dissent = []
        if bear and bear.card_ids:
            dissent.append({"view": "bear case", "text": bear.text, "card_ids": bear.card_ids})
        if risk and risk.text and risk.stance != "contained":
            dissent.append({"view": "risk case", "text": risk.text, "card_ids": []})
        judge_note = ""
        rt = runtime or AgentRuntime()
        if rt.provider and rt.corpus and rt.ledger and agent_llm and pack.cards:
            picks = pack.cards[:2]
            phrased = agent_llm.phrase_from_cards(
                "judge_summary", stance, picks, pack, rt.provider, rt.corpus, rt.ledger, rt.out_dir)
            if phrased:
                judge_note, _, _, audit = phrased
                dissent.append({"view": "judge phrasing (non-binding)",
                                "text": judge_note + (" [unfaithful trace flagged]" if audit.get(
                                    "flagged_unfaithful") else ""),
                                "card_ids": [c.card_id for c in picks]})
        return Thesis(company=pack.company, sector=pack.sector, stance=stance,
                      probability=probability, horizon_days=horizon, drivers=drivers,
                      dissent=dissent, arguments=[a.to_dict() for a in arguments],
                      evidence_score=balance, feature_score=0.0)
