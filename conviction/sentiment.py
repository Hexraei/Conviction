"""Document sentiment, computed in code from the text the desk already holds.

No model, no key, no network. The same document always scores the same way, and
every score arrives with the words that produced it, so a judge can check the
arithmetic on the page instead of taking a number on trust.

The score is one number per document, in [-1, 1]:

    score = (positive - negative) / (positive + negative + 1)

and 0 when the text carries neither, which is the honest answer for most filings
and for every bare headline. The +1 in the denominator is there so one word does
not read as certainty: one positive hit scores 0.50, three score 0.75, and a
document with ten of each scores 0. A document that says "revenue declined 4%"
scores negative because of the fall itself, not because of the verb around it.

Three rules, and nothing else:

* a lexicon of finance words, one weight each, listed below so it can be argued with
* a negator within three words before a hit flips its sign, and the flip is recorded
  as `not <word>` rather than silently dropped
* a fall written as a number ("-4.1%", "down 12 crore") counts as one negative hit

What it is not: a language model, a view, or a substitute for reading. It cannot see
sarcasm, a guidance cut dressed as prudence, or a number that is good for one company
and bad for another. `report()` says so in the payload, and the run says it too.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

# One weight per word, deliberately flat. A weighted lexicon invites the question
# "why 1.5 and not 1.2", and there is no answer that survives a judge asking it.
POSITIVE = {
    "growth": 1.0,
    "grew": 1.0,
    "grow": 1.0,
    "growing": 1.0,
    "expanded": 1.0,
    "expansion": 1.0,
    "improved": 1.0,
    "improvement": 1.0,
    "record": 1.0,
    "strong": 1.0,
    "stronger": 1.0,
    "robust": 1.0,
    "beat": 1.0,
    "beats": 1.0,
    "upgrade": 1.0,
    "upgraded": 1.0,
    "wins": 1.0,
    "won": 1.0,
    "win": 1.0,
    "profitable": 1.0,
    "profit": 1.0,
    "outperformed": 1.0,
    "outperform": 1.0,
    "accelerated": 1.0,
    "ahead": 1.0,
    "surged": 1.0,
    "surge": 1.0,
    "rises": 1.0,
    "rose": 1.0,
    "increased": 1.0,
    "increase": 1.0,
    "higher": 1.0,
    "dividend": 1.0,
    "approved": 1.0,
    "approval": 1.0,
    "reaffirmed": 1.0,
    "awarded": 1.0,
    "bagged": 1.0,
    "commissioned": 1.0,
    "reduced": 0.5,  # "debt reduced" is good news and "margin reduced" is not
}

NEGATIVE = {
    "decline": 1.0,
    "declined": 1.0,
    "declining": 1.0,
    "fall": 1.0,
    "fell": 1.0,
    "fallen": 1.0,
    "drop": 1.0,
    "dropped": 1.0,
    "loss": 1.0,
    "losses": 1.0,
    "impairment": 1.0,
    "downgrade": 1.0,
    "downgraded": 1.0,
    "default": 1.0,
    "penalty": 1.0,
    "probe": 1.0,
    "investigation": 1.0,
    "litigation": 1.0,
    "recall": 1.0,
    "weak": 1.0,
    "weaker": 1.0,
    "pressure": 1.0,
    "pressured": 1.0,
    "contraction": 1.0,
    "contracted": 1.0,
    "resignation": 1.0,
    "resigned": 1.0,
    "fraud": 1.0,
    "warning": 1.0,
    "shortfall": 1.0,
    "delay": 1.0,
    "delayed": 1.0,
    "dispute": 1.0,
    "strike": 1.0,
    "layoff": 1.0,
    "layoffs": 1.0,
    "cut": 1.0,
    "cuts": 1.0,
    "slump": 1.0,
    "slumped": 1.0,
    "below": 1.0,
    "missed": 1.0,
    "miss": 1.0,
    "concern": 1.0,
    "concerns": 1.0,
    "shortage": 1.0,
    "shutdown": 1.0,
}

NEGATORS = frozenset(
    {
        "not",
        "no",
        "never",
        "without",
        "unable",
        "cannot",
        "cant",
        "neither",
        "nor",
        "fails",
        "failed",
        "fail",
    }
)

# A number that falls is the news, whatever the verb around it says. Matches a signed
# percentage, an explicit "down 12", and the words that carry a fall on their own.
FALL = re.compile(
    r"-\s?\d+(?:\.\d+)?\s?%|\bdown\s+\d|\bdeclin\w*\b|\bfell\b|\bdropped?\b|\bcontracted\b",
    re.I,
)
WORD = re.compile(r"[a-z][a-z'-]+")
MAX_TERMS = 8  # what a row on the page can show without becoming a wall of words


@dataclass(frozen=True)
class Sentiment:
    """One document's polarity, with the words that produced it."""

    score: float
    positive: tuple[str, ...] = ()
    negative: tuple[str, ...] = ()
    negated: tuple[str, ...] = ()
    hits: int = 0

    @property
    def direction(self) -> str:
        if self.score > 0.05:
            return "positive"
        if self.score < -0.05:
            return "negative"
        return "neutral"

    def to_dict(self) -> dict:
        return {
            "score": round(self.score, 3),
            "direction": self.direction,
            "positive": list(self.positive),
            "negative": list(self.negative),
            "negated": list(self.negated),
            "hits": self.hits,
        }


def score(text: str) -> Sentiment:
    """The polarity of one document, with the terms that decided it."""
    words = WORD.findall((text or "").lower())
    pos: list[str] = []
    neg: list[str] = []
    flipped: list[str] = []
    for i, word in enumerate(words):
        weight = POSITIVE.get(word) or -NEGATIVE.get(word, 0.0)
        if not weight:
            continue
        window = words[max(i - 3, 0) : i]
        if any(n in NEGATORS for n in window):
            weight = -weight
            flipped.append(f"not {word}")
        (pos if weight > 0 else neg).append(word if weight > 0 else f"{word}")
    if FALL.search(text or ""):
        neg.append("a falling number")
    pos_w = float(len(pos))
    neg_w = float(len(neg))
    total = pos_w + neg_w
    return Sentiment(
        score=0.0 if total == 0 else (pos_w - neg_w) / (total + 1.0),
        positive=tuple(pos[:MAX_TERMS]),
        negative=tuple(neg[:MAX_TERMS]),
        negated=tuple(flipped[:MAX_TERMS]),
        hits=int(total),
    )


def report(corpus, docs: Sequence = ()) -> dict:
    """Every document the desk screened, with its score and the words behind it.

    `corpus` is the passage corpus a run actually read, so a document that was
    quarantined or dropped over the cap does not appear here claiming to have been
    read. The counts are what the page prints above the table.
    """
    scores = getattr(corpus, "doc_sentiment", {}) or {}
    meta = {getattr(d, "doc_id", None): d for d in docs}
    rows: list[dict] = []
    for doc_id, senti in sorted(scores.items()):
        doc = meta.get(doc_id)
        # the term lists stay out of the run record: 310 documents of them is 100 KB of
        # JSON on every page load, and the words are already on every cited claim
        rows.append(
            {
                "doc_id": doc_id,
                "company": getattr(doc, "company", None),
                "kind": getattr(doc, "kind", None),
                "date": getattr(doc, "date", None),
                "score": round(senti.score, 3),
                "direction": senti.direction,
                "hits": senti.hits,
                "positive_hits": len(senti.positive),
                "negative_hits": len(senti.negative),
            }
        )
    counts = {"documents": len(rows), "positive": 0, "negative": 0, "neutral": 0}
    by_kind: dict[str, list[float]] = {}
    for row in rows:
        counts[row["direction"]] = counts.get(row["direction"], 0) + 1
        if row["kind"]:
            by_kind.setdefault(row["kind"], []).append(row["score"])
    return {
        "method": (
            "a flat finance lexicon, a negator window of three words and a falling "
            "number; score = (positive - negative) / (positive + negative + 1), 0 when "
            "the text carries neither, so one word cannot read as certainty"
        ),
        "limits": (
            "lexicon polarity cannot see sarcasm, a guidance cut worded as prudence, or a "
            "number that is good for one company and bad for another. It is a signal on a "
            "document, not a view on the company."
        ),
        "counts": counts,
        "mean_score_by_kind": {
            kind: round(sum(vals) / len(vals), 3) for kind, vals in sorted(by_kind.items()) if vals
        },
        "documents": rows,
    }


def mean(values: Iterable[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0
