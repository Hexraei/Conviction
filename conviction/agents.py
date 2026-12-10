"""The desk: one research agent, three debating agents, one judge.

None of them can assert anything without an evidence card, and a card only
exists because a passage of the supplied dataset was retrieved, quoted and
verified. The judge cannot upgrade a claim the verifier refused.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache

from .adapter import DataAdapter, PriceRow

from .config import BUDGET, EVIDENCE, STANCE_CAUTIOUS, STANCE_CONSTRUCTIVE
from .corpus import Corpus, reads_as_prose, split_sentences
from .stance import stance_from_balance
from .debate_evidence import (
    NO_BEAR_CASE,
    NO_BULL_CASE,
    case_sentence,
    evidence_weight,
    is_boilerplate,
    reads_against,
    reads_for,
    split_by_side,
)
from .manipulation import NEGATIVE_WORDS, POSITIVE_WORDS
from .providers import TokenLedger
from .stance import stance_from_balance

TOPIC_QUERIES = [
    ("revenue growth", "revenue growth demand"),
    ("margins", "operating margin profitability"),
    ("order book", "order book pipeline capacity"),
    ("guidance", "management guidance outlook"),
    ("risks", "risk factors litigation probe recall"),
    ("balance sheet", "debt leverage cash flow"),
]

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
    span: tuple[int, int]
    signal: float
    topic: str
    source_url: str | None = None
    fetched_at: str | None = None

    def to_dict(self) -> dict:
        return {
            "card_id": self.card_id,
            "company": self.company,
            "doc_id": self.doc_id,
            "source_url": self.source_url,
            "fetched_at": self.fetched_at,
            "passage_id": self.passage_id,
            "date": self.date,
            "source": self.source,
            "kind": self.kind,
            "reliability": round(self.reliability, 2),
            "quote": self.quote,
            "span": list(self.span),
            "signal": round(self.signal, 2),
            "topic": self.topic,
        }


@dataclass
class PriceStats:
    last_close: float = 0.0
    momentum_20: float = 0.0
    momentum_60: float = 0.0
    vol_60: float = 0.0
    drawdown_120: float = 0.0
    rel_strength_20: float = 0.0
    volume_trend: float = 0.0
    avg_turnover: float = 0.0

    def to_dict(self) -> dict:
        return {k: round(v, 4) for k, v in self.__dict__.items()}


@dataclass
class EvidencePack:
    company: str
    sector: str
    stats: PriceStats
    cards: list[EvidenceCard] = field(default_factory=list)
    blocked_claims: list[dict] = field(default_factory=list)
    note: str = ""


def _pct(a: float, b: float) -> float:
    return (a / b - 1.0) if b else 0.0


def _pct0(value: float) -> str:
    """A whole-percent label that never prints "-0%": a hair under zero is zero."""
    return f"{(0.0 if abs(value) < 0.005 else value):.0%}"


def price_stats(rows: Sequence[PriceRow], index: Sequence[PriceRow]) -> PriceStats:
    if len(rows) < 65:
        return PriceStats(last_close=rows[-1].close if rows else 0.0)
    closes = [r.close for r in rows]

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
    return PriceStats(
        last_close=closes[-1],
        momentum_20=window_momentum(20),
        momentum_60=window_momentum(60),
        vol_60=vol,
        drawdown_120=drawdown,
        rel_strength_20=window_momentum(20) - idx20,
        volume_trend=(v20 / v60 - 1.0) if v60 else 0.0,
        avg_turnover=turnover,
    )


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


@lru_cache(maxsize=4096)
def _parse_day(text: str) -> datetime | None:
    """Parse the date part of a timestamp once per distinct string."""
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d")
    except ValueError:
        return None


def driver_cards(cards: Sequence[EvidenceCard], limit: int) -> list[EvidenceCard]:
    """The cards that can be quoted as drivers, in their existing order.

    A card whose quote is a table row or a form field cannot be read out loud, so it is not
    offered as a reason. When no card for a name reads as prose, the whole list comes back:
    a name with an awkward source still says what the desk found, rather than saying nothing.
    """
    readable = [c for c in cards if reads_as_prose(c.quote)]
    return (readable or list(cards))[:limit]


def _recency_weight(date: str, as_of: str, half_life: float) -> float:
    d0, d1 = _parse_day(date), _parse_day(as_of)
    if d0 is None or d1 is None:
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
        cards: list[EvidenceCard] = []
        injected_ids: set[str] = set()
        seen_sentences: set = set()
        # An item someone typed into the desk is read whatever it says. Retrieval ranks by
        # relevance to a fixed topic query, so a claim about an auditor never surfaces as a
        # candidate under a company's earnings query and no agent ever sees it. The injected
        # passages are seeded into every topic for that company instead.
        seeded = self._injected_passages(company)
        for topic, query in TOPIC_QUERIES:
            hits = list(seeded) + self.corpus.retrieve(
                query,
                k=EVIDENCE["per_query"],
                company=company,
                min_reliability=EVIDENCE["min_reliability"],
            )
            for passage, _score in hits:
                for sent in split_sentences(passage.text):
                    key = (passage.doc_id, sent.text[:60])
                    if key in seen_sentences:
                        continue
                    sig = _polarity(sent.text)
                    has_number = bool(re.search(r"\d", sent.text))
                    injected = "injected" in (getattr(passage, "flags", ()) or ())
                    if sig == 0.0 and not has_number and not injected:
                        continue
                    if not injected and not (
                        set(re.findall(r"[a-z]+", sent.text.lower())) & set(query.split())
                    ):
                        continue
                    seen_sentences.add(key)
                    if injected:
                        injected_ids.add(f"{passage.passage_id}-{len(cards):02d}")
                    cards.append(
                        EvidenceCard(
                            card_id=f"{passage.passage_id}-{len(cards):02d}",
                            company=company,
                            doc_id=passage.doc_id,
                            passage_id=passage.passage_id,
                            date=passage.date,
                            source=passage.source,
                            kind=passage.kind,
                            reliability=passage.reliability,
                            quote=sent.text,
                            span=(sent.start, sent.end),
                            signal=sig,
                            topic=topic,
                            source_url=passage.source_url,
                            fetched_at=passage.fetched_at,
                        )
                    )
                    if len(cards) >= EVIDENCE["top_k"] * len(TOPIC_QUERIES):
                        break
        # Sorting by signal strength would drop a claim that carries no sentiment word and
        # no number, which is what a rumour looks like, so the injected sentences keep their
        # slots and the rest fill what is left.
        injected_cards = [c for c in cards if c.card_id in injected_ids]
        rest = [c for c in cards if c.card_id not in injected_ids]
        rest.sort(key=lambda c: -abs(c.signal) * c.reliability)
        room = max(BUDGET["max_evidence_cards"] - len(injected_cards), 0)
        cards = injected_cards + rest[:room]
        if not cards:
            cards = self._headline_cards(company)
        self.ledger.spend(sum(len(c.quote) // 4 for c in cards))
        return EvidencePack(company=company, sector=sector, stats=stats, cards=cards)

    def _injected_passages(self, company: str) -> list[tuple[object, float]]:
        """The passages of any item typed into the desk: this company's, or market-wide."""
        return [
            (p, 1.0)
            for p in self.corpus.passages
            if "injected" in (getattr(p, "flags", ()) or ())
            and p.status == "usable"
            and (not p.company or p.company == company)
        ]

    def _headline_cards(self, company: str) -> list[EvidenceCard]:
        """Cards from the company's own recent headlines, when no topic query matched.

        A live pull has no filings, so its evidence is the headlines the desk downloaded,
        and those rarely use the words the topic queries are built from ("operating
        margin profitability"). Without this the desk reads 150 documents about 25
        companies and cites none of them, which is the opposite of its promise. The gate
        does not move: every card is a verbatim sentence from a passage it names, and the
        verifier re-checks it like any other claim.
        """
        passages = [
            p
            for p in self.corpus.passages
            if p.status == "usable"
            and p.company == company
            and p.reliability >= EVIDENCE["min_reliability"]
        ]
        passages.sort(key=lambda p: p.date, reverse=True)
        cards: list[EvidenceCard] = []
        for passage in passages:
            for sent in split_sentences(passage.text):
                cards.append(
                    EvidenceCard(
                        card_id=f"{passage.passage_id}-{len(cards):02d}",
                        company=company,
                        doc_id=passage.doc_id,
                        passage_id=passage.passage_id,
                        date=passage.date,
                        source=passage.source,
                        kind=passage.kind,
                        reliability=passage.reliability,
                        quote=sent.text,
                        span=(sent.start, sent.end),
                        signal=_polarity(sent.text),
                        topic="headlines",
                        source_url=passage.source_url,
                        fetched_at=passage.fetched_at,
                    )
                )
            if len(cards) >= BUDGET["max_evidence_cards"]:
                break
        cards.sort(key=lambda c: (-abs(c.signal) * c.reliability, c.date))
        return cards[: BUDGET["max_evidence_cards"]]


@dataclass
class Argument:
    agent: str
    stance: str
    text: str
    card_ids: list[str]
    strength: float
    # how this side answered the other side's strongest point, when a debate ran
    answers: dict | None = None
    # the verified sentences a side with no case screened, shown to a reader but kept out
    # of `text` so the model prompt and its cache key do not move
    cited: str = ""
    # who produced this side's argument: "model" when the reply verified, "rules" when the
    # deterministic agent argued it. Set where the text is written, so the page can label
    # each side on its own instead of carrying one label for the whole debate.
    argued_by: str = "rules"

    @property
    def shown(self) -> str:
        """What a reader sees: the argument, plus the sentence naming the evidence it used.

        A side with no filing-language case opens with "no evidence survived screening" and
        then names the statements it does argue from, so the opener is dropped when there is
        something to list: one sentence, not one that says nothing and one that says what.
        """
        if self.cited and self.text in (NO_BULL_CASE, NO_BEAR_CASE):
            return self.cited
        return f"{self.text} {self.cited}".strip() if self.cited else self.text

    def to_dict(self) -> dict:
        shown = self.shown
        out = {
            "agent": self.agent,
            "stance": self.stance,
            "text": shown,
            "card_ids": self.card_ids,
            "strength": round(self.strength, 3),
            "argued_by": self.argued_by,
        }
        if self.answers:
            out["answers"] = self.answers
        return out


class BullAgent:
    name = "bull"

    def argue(self, pack: EvidencePack) -> Argument:
        picks = [
            c
            for c in pack.cards
            if c.signal > 0 and not is_boilerplate(c.quote) and reads_for(c.quote)
        ][:3]
        if not picks:
            # No filing-language case, so argue from the statements the bundle does hold.
            held, _against_cards = split_by_side(pack.cards, pack.company)
            return Argument(
                self.name,
                "constructive",
                NO_BULL_CASE,
                [c.card_id for c in held],
                evidence_weight(held),
                cited=case_sentence(held, pack.cards, "for"),
            )
        text = " ".join(f"{c.quote} [{c.passage_id}]" for c in picks)
        strength = sum(c.signal * c.reliability for c in picks)
        return Argument(self.name, "constructive", text, [c.card_id for c in picks], strength)


class BearAgent:
    name = "bear"

    def argue(self, pack: EvidencePack) -> Argument:
        picks = [
            c
            for c in pack.cards
            if c.signal < 0 and not is_boilerplate(c.quote) and reads_against(c.quote)
        ][:3]
        if not picks:
            _for_bull, held = split_by_side(pack.cards, pack.company)
            return Argument(
                self.name,
                "cautious",
                NO_BEAR_CASE,
                [c.card_id for c in held],
                evidence_weight(held),
                cited=case_sentence(held, pack.cards, "against"),
            )
        text = " ".join(f"{c.quote} [{c.passage_id}]" for c in picks)
        strength = sum(-c.signal * c.reliability for c in picks)
        return Argument(self.name, "cautious", text, [c.card_id for c in picks], strength)


class RiskAgent:
    """Argues from price behaviour and the absence of evidence, not from news tone."""

    name = "risk"

    def argue(self, pack: EvidencePack) -> Argument:
        s = pack.stats
        points = []
        if s.vol_60 > 0.45:
            points.append(f"realised volatility of {s.vol_60:.0%} annualised")
        if s.drawdown_120 < -0.20:
            points.append(f"{_pct0(s.drawdown_120)} off its 120-day peak")
        if s.volume_trend < -0.25:
            points.append(
                f"traded volume down {abs(s.volume_trend):.0%} against its 60-day average"
            )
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
    drivers: list[dict]
    dissent: list[dict]
    arguments: list[dict]
    evidence_score: float
    feature_score: float

    def to_dict(self) -> dict:
        return {
            "company": self.company,
            "sector": self.sector,
            "stance": self.stance,
            "probability": round(self.probability, 4),
            "horizon_days": self.horizon_days,
            "drivers": self.drivers,
            "dissent": self.dissent,
            "arguments": self.arguments,
            "evidence_score": round(self.evidence_score, 4),
            "feature_score": round(self.feature_score, 4),
        }


class JudgeAgent:
    """Weighs the debate and forms the thesis. Cannot raise a claim's grounding."""

    name = "judge"

    def decide(
        self, pack: EvidencePack, arguments: Sequence[Argument], probability: float, horizon: int
    ) -> Thesis:
        bull = next((a for a in arguments if a.agent == "bull"), None)
        bear = next((a for a in arguments if a.agent == "bear"), None)
        risk = next((a for a in arguments if a.agent == "risk"), None)
        balance = (
            (bull.strength if bull else 0.0)
            - (bear.strength if bear else 0.0)
            - 0.3 * (risk.strength if risk else 0.0)
        )
        stance = stance_from_balance(balance, probability)
        drivers = []
        for card in driver_cards(pack.cards, 6):
            if card.signal == 0 and not re.search(r"\d", card.quote):
                continue
            drivers.append(
                {
                    "claim": card.quote,
                    "doc_id": card.doc_id,
                    "passage_id": card.passage_id,
                    "topic": card.topic,
                    "signal": round(card.signal, 2),
                    "source_reliability": round(card.reliability, 2),
                    "source_url": card.source_url,
                    "fetched_at": card.fetched_at,
                }
            )
        dissent = []
        if bear and bear.card_ids:
            dissent.append({"view": "bear case", "text": bear.shown, "card_ids": bear.card_ids})
        if risk and risk.text and risk.stance != "contained":
            dissent.append({"view": "risk case", "text": risk.text, "card_ids": []})
        return Thesis(
            company=pack.company,
            sector=pack.sector,
            stance=stance,
            probability=probability,
            horizon_days=horizon,
            drivers=drivers,
            dissent=dissent,
            arguments=[a.to_dict() for a in arguments],
            evidence_score=balance,
            feature_score=0.0,
        )
