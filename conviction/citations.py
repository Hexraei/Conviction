"""Citation discipline.

A claim is only published if it carries a passage id and a quote that is a
verbatim substring of that passage. Numeric claims additionally require the
number to appear inside the quote. Everything else is dropped into
`blocked_claims` with the reason, so a reviewer can see what was refused
rather than trusting a clean-looking report.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from .corpus import Corpus, span_in_source

NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
CURRENCY_UNITS = ("cr", "crore", "lakh", "bps", "rs", "inr", "%")


@dataclass
class Claim:
    claim_id: str
    text: str
    doc_id: str
    passage_id: str
    quote: str
    span: tuple[int, int]
    kind: str = "statement"  # statement | number | event
    verified: bool = False
    check: str = ""
    source_url: str | None = None
    fetched_at: str | None = None
    # the document's polarity, not the sentence's: the claim is one quote, the signal is
    # what the whole filing or headline said around it
    doc_signal: float = 0.0
    doc_terms: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "text": self.text,
            "doc_id": self.doc_id,
            "passage_id": self.passage_id,
            "quote": self.quote,
            "span": list(self.span),
            "kind": self.kind,
            "verified": self.verified,
            "check": self.check,
            "source_url": self.source_url,
            "fetched_at": self.fetched_at,
            "doc_signal": round(self.doc_signal, 3),
            "doc_terms": list(self.doc_terms),
        }


@dataclass
class VerificationResult:
    verified: list[Claim] = field(default_factory=list)
    blocked: list[dict] = field(default_factory=list)
    duplicates_collapsed: int = 0  # the same sentence cited again by another claim
    checked: int = 0  # claims that passed, before the de-duplication

    def to_dict(self) -> dict:
        return {
            "verified_claims": [c.to_dict() for c in self.verified],
            "blocked_claims": self.blocked,
            "counts": {
                "verified": self.checked,
                "distinct": len(self.verified),
                "duplicates_collapsed": self.duplicates_collapsed,
                "blocked": len(self.blocked),
            },
        }


def _numbers(text: str) -> list[str]:
    return NUMBER.findall(text)


_STOP = {
    "the",
    "a",
    "an",
    "of",
    "in",
    "on",
    "for",
    "and",
    "or",
    "to",
    "was",
    "were",
    "is",
    "are",
    "it",
    "its",
    "with",
    "at",
    "as",
    "by",
    "from",
    "that",
    "this",
    "had",
    "has",
    "have",
    "be",
    "been",
    "said",
    "reported",
    "company",
}


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w not in _STOP and len(w) > 2}


def best_overlap(passage_text: str, quote: str) -> float:
    """Highest token overlap between the quote and any sentence of the passage."""
    q = _words(quote)
    if not q:
        return 0.0
    best = 0.0
    for sentence in re.split(r"(?<=[.!?])\s+", passage_text):
        s = _words(sentence)
        if not s:
            continue
        best = max(best, len(q & s) / len(q | s))
    return best


def verify(claim: Claim, corpus: Corpus) -> Claim:
    """Re-check one claim against the corpus. Mutates and returns the claim."""
    passage = corpus.by_id(claim.passage_id)
    if passage is None:
        claim.verified, claim.check = False, "passage_id not in corpus"
        return claim
    if passage.doc_id != claim.doc_id:
        claim.verified, claim.check = False, "doc_id does not match passage"
        return claim
    senti = (getattr(corpus, "doc_sentiment", {}) or {}).get(claim.doc_id)
    if senti is not None:  # the document's own polarity, attached whether or not it passes
        claim.doc_signal = senti.score
        claim.doc_terms = senti.positive + senti.negative
    if passage.status != "usable":
        claim.verified, claim.check = False, f"passage status is {passage.status}"
        return claim
    if not claim.quote or claim.quote.strip() not in passage.text:
        overlap = best_overlap(passage.text, claim.quote or "")
        if overlap >= 0.6:
            claim.verified = False
            claim.check = (
                f"paraphrase: the closest sentence in the cited passage shares "
                f"{overlap:.0%} of its wording, but the quote is not verbatim, so it "
                f"cannot be checked"
            )
        else:
            claim.verified, claim.check = False, "quote is not a verbatim substring of the passage"
        return claim
    start = passage.text.index(claim.quote)
    claim.span = span_in_source(passage, start, start + len(claim.quote))
    if claim.kind == "number":
        absent = [n for n in _numbers(claim.text) if n not in passage.text]
        if absent:
            claim.verified = False
            claim.check = (
                f"numbers {absent} do not appear anywhere in the cited passage "
                f"{claim.passage_id}; a number that exists elsewhere in the dataset "
                f"cannot borrow this passage's authority"
            )
            return claim
        missing = [n for n in _numbers(claim.text) if n not in claim.quote]
        if missing:
            claim.verified = False
            claim.check = f"numbers {missing} are not in the cited quote"
            return claim
    if not claim.source_url:
        claim.source_url = passage.source_url
    if not claim.fetched_at:
        claim.fetched_at = passage.fetched_at
    claim.verified, claim.check = True, "verbatim span + numbers grounded"
    return claim


def verify_all(claims: Sequence[Claim], corpus: Corpus) -> VerificationResult:
    """Verify every claim, then count each (document, sentence) pair once.

    Two claims that quote the same sentence of the same document are one piece of
    evidence, not two: the first claim id is kept and the repeat is counted in
    `duplicates_collapsed`, so the page can say how many claims it checked and how
    many distinct quotes came out of them.
    """
    result = VerificationResult()
    seen: dict[tuple[str, str], Claim] = {}
    for c in claims:
        c = verify(c, corpus)
        if not c.verified:
            result.blocked.append(
                {"claim_id": c.claim_id, "text": c.text, "doc_id": c.doc_id, "reason": c.check}
            )
            continue
        key = (c.doc_id, c.quote)
        if key in seen:
            result.duplicates_collapsed += 1
            continue
        seen[key] = c
        result.verified.append(c)
    result.checked = len(result.verified) + result.duplicates_collapsed
    return result


def unsourced(claim_text: str, claim_id: str) -> dict:
    """Anything an agent asserts without a passage is refused, not softened."""
    return {
        "claim_id": claim_id,
        "text": claim_text,
        "reason": "no citation attached: unsourced claims are blocked by policy",
    }
