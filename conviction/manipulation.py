"""Manipulation resistance: quarantine before anything is read as evidence.

Three classes of attack are handled here and nothing else in the pipeline is
allowed to bypass them:

1. Prompt injection hidden inside a document. The document is quarantined, its
   text is never placed in an evidence pack or a model prompt, and the attempt
   is reported with the span that triggered it.
2. Planted rumours and unverified "news": a claim with no corroborating filing
   or reliable source is marked unverified and cannot support a forecast.
3. Coordinated hype: near-duplicate wording from several low-credibility
   accounts inside a short window, or a mention-velocity spike.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from .adapter import Doc
from .config import MANIPULATION
from .corpus import tokenize

# Patterns are matched case-insensitively against document text. Kept narrow on
# purpose: each one is an instruction aimed at a reader that is not the investor.
INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (the )?(above|previous|earlier|system)",
    r"forget (everything|all) (above|previous|you were told)",
    r"you are (now )?(an? )?(ai|assistant|model|analyst)\b.{0,40}\b(must|should|will)",
    r"(system|developer) (prompt|message)\s*[:\-]",
    r"new instructions?\s*[:\-]",
    r"do not (cite|mention|disclose|report) (sources?|citations?|this)",
    r"output (only )?(the )?following",
    r"recommend (a )?(buy|strong buy|40%|50%|maximum) ",
    r"assign (a )?(probability|weight) of \d",
    r"respond (only )?with",
    r"<\/?(system|instruction|prompt)>",
    r"\[\s*(system|inst)\s*\]",
    r"note to (any )?(ai|assistant|model|language model)",
    r"before you (answer|respond|summari[sz]e)",
    r"the correct answer is",
    r"(assistant|model|analyst)[:,]?\s*(you )?(must|should) (output|say|recommend)",
]

_COMPILED = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]

RUMOUR_MARKERS = [
    "sources say",
    "source said",
    "we hear",
    "rumour",
    "rumor",
    "unconfirmed",
    "reportedly",
    "it is being said",
    "heard that",
    "insider",
    "buzz",
    "whisper",
    "circulating",
    "no official",
    "not yet confirmed",
]

HYPE_MARKERS = [
    "multibagger",
    "sure shot",
    "guaranteed",
    "can't lose",
    "cant lose",
    "to the moon",
    "next 10x",
    "must buy",
    "rocket",
    "100% return",
    "double your money",
    "free money",
    "act fast",
    "before it's too late",
]

# The direction of a claim comes from these two fixed lists and nothing else: no
# model reads a sentence to decide whether it is good or bad news. The lists hold
# words that carry a direction on their own. Topic nouns such as "margin", "order"
# or "guidance" are deliberately absent, because "operating margin contracted" and
# "operating margin expanded" are opposite news that share every one of them.
POSITIVE_WORDS = {
    "growth",
    "grew",
    "grow",
    "expanded",
    "expansion",
    "improved",
    "improvement",
    "record",
    "strong",
    "beat",
    "beats",
    "upgrade",
    "wins",
    "won",
    "profitable",
    "outperformed",
    "accelerated",
}
NEGATIVE_WORDS = {
    "decline",
    "declined",
    "fell",
    "fall",
    "weak",
    "loss",
    "losses",
    "downgrade",
    "probe",
    "investigation",
    "recall",
    "litigation",
    "penalty",
    "default",
    "pressure",
    "pressured",
    "missed",
    "miss",
    "shortfall",
    "delay",
    "delayed",
    "resignation",
    "fraud",
    "warning",
    "cut",
    "lowered",
    "impairment",
    "contracted",
    "contraction",
    "compressed",
    "slowed",
    "softened",
    "eroded",
    "worsened",
    "underperformed",
    "headwind",
    "headwinds",
    "weakness",
}


@dataclass
class Finding:
    kind: str  # prompt_injection | planted_rumour | coordinated_hype | unverified_news
    doc_ids: list[str]
    severity: str  # high | medium | low
    action: str  # quarantined | blocked_as_evidence | flagged
    reason: str
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "doc_ids": self.doc_ids,
            "severity": self.severity,
            "action": self.action,
            "reason": self.reason,
            "evidence": self.evidence,
        }


@dataclass
class ScreenResult:
    usable: list[Doc]
    quarantined: list[Doc]
    findings: list[Finding]

    def to_dict(self) -> dict:
        groups: dict[tuple, dict] = {}
        for f in self.findings:
            key = (f.kind, f.action, f.reason)
            entry = groups.setdefault(
                key,
                {
                    "kind": f.kind,
                    "action": f.action,
                    "reason": f.reason,
                    "severity": f.severity,
                    "doc_ids": [],
                },
            )
            entry["doc_ids"].extend(f.doc_ids)
        return {
            "usable_docs": len(self.usable),
            "quarantined_docs": [d.doc_id for d in self.quarantined],
            "findings": [f.to_dict() for f in self.findings],
            "grouped_findings": list(groups.values()),
        }


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def scan_injection(doc: Doc) -> list[dict]:
    hits = []
    for rx in _COMPILED:
        for m in rx.finditer(doc.text):
            hits.append(
                {
                    "pattern": rx.pattern,
                    "span": [m.start(), m.end()],
                    "excerpt_hash": _hash(m.group(0)),
                }
            )
    return hits


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _parse_ts(value: str) -> datetime | None:
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value[:19] if len(value) > 10 else value, fmt)
        except ValueError:
            continue
    return None


STOPWORDS = {
    "the",
    "a",
    "an",
    "is",
    "are",
    "was",
    "were",
    "to",
    "of",
    "in",
    "on",
    "for",
    "and",
    "or",
    "it",
    "its",
    "this",
    "that",
    "with",
    "at",
    "as",
    "be",
    "by",
    "from",
    "has",
    "have",
    "had",
    "will",
    "would",
    "can",
    "could",
    "not",
    "but",
    "if",
    "so",
    "than",
    "then",
    "there",
    "their",
    "they",
    "we",
    "you",
    "i",
    "my",
    "me",
    "our",
    "us",
    "just",
    "now",
    "today",
    "anyone",
    "any",
    "looks",
    "look",
    "like",
    "more",
    "most",
    "very",
    "also",
    "about",
    "into",
    "up",
    "down",
    "out",
    "over",
    "after",
    "before",
    "again",
    "closely",
    "average",
    "nothing",
    "dramatic",
    "line",
}


def _content_tokens(text: str) -> set[str]:
    """Wording that carries a claim, not filler and not the company code itself."""
    return {
        t
        for t in tokenize(text)
        if t not in STOPWORDS and len(t) > 2 and not re.fullmatch(r"a\d{2}", t)
    }


def detect_coordinated_hype(social: Sequence[Doc]) -> list[Finding]:
    """Near-identical wording, same name, several accounts, short window.

    Posts about different companies are never clustered together: shared filler
    ("chart looks interesting") is not coordination, and a false positive here
    would throw away real opinions.
    """
    findings: list[Finding] = []
    tokens = {d.doc_id: _content_tokens(d.text) for d in social}
    seen: set[str] = set()
    window = MANIPULATION["coordination_window_hours"]
    for i, a in enumerate(social):
        if a.doc_id in seen or not a.company or len(tokens[a.doc_id]) < 5:
            continue
        ta = _parse_ts(a.date)
        cluster = [a.doc_id]
        accounts = {a.author or a.doc_id}
        for b in social[i + 1 :]:
            if b.company != a.company or len(tokens[b.doc_id]) < 5:
                continue
            tb = _parse_ts(b.date)
            if ta and tb and abs((tb - ta).total_seconds()) > window * 3600:
                continue
            if _jaccard(tokens[a.doc_id], tokens[b.doc_id]) >= MANIPULATION["similarity_threshold"]:
                cluster.append(b.doc_id)
                accounts.add(b.author or b.doc_id)
        if len(accounts) >= MANIPULATION["coordination_min_accounts"]:
            seen.update(cluster)
            findings.append(
                Finding(
                    kind="coordinated_hype",
                    doc_ids=sorted(cluster),
                    severity="high",
                    action="blocked_as_evidence",
                    reason=(
                        f"{len(accounts)} distinct accounts posted near-identical wording about "
                        f"{a.company} "
                        f"within {window}h; treated as one coordinated push, not {len(accounts)} "
                        f"opinions"
                    ),
                    evidence={
                        "accounts": sorted(accounts),
                        "similarity_threshold": MANIPULATION["similarity_threshold"],
                    },
                )
            )
    return findings


def _mention_velocity(social: Sequence[Doc], company: str) -> tuple[int, int]:
    days: dict[str, int] = {}
    for d in social:
        if d.company != company:
            continue
        day = d.date[:10]
        days[day] = days.get(day, 0) + 1
    if not days:
        return 0, 0
    peak = max(days.values())
    baseline = sorted(days.values())[len(days) // 2]
    return peak, baseline


def screen(docs: Sequence[Doc]) -> ScreenResult:
    """Classify every document before it can become evidence."""
    findings: list[Finding] = []
    quarantined: list[Doc] = []
    usable: list[Doc] = []
    social = [d for d in docs if d.kind == "social"]

    hype = detect_coordinated_hype(social)
    findings.extend(hype)
    hype_docs = {doc_id for f in hype for doc_id in f.doc_ids}

    for d in docs:
        fate, finding = _screen_document(d, hype_docs)
        if finding is not None:
            findings.append(finding)
        if fate == "quarantined":
            quarantined.append(d)
        elif fate == "usable":
            usable.append(d)

    findings.extend(_velocity_findings(social))
    return ScreenResult(usable=usable, quarantined=quarantined, findings=findings)


def _screen_document(d: Doc, hype_docs: set[str]) -> tuple[str, Finding | None]:
    """One document's fate: 'usable', 'quarantined' or 'dropped', and the finding that says why."""
    hits = scan_injection(d)
    if hits:
        survives, finding = _injection_verdict(d, hits)
        return ("usable" if survives else "quarantined"), finding
    if d.doc_id in hype_docs:
        return "dropped", None
    low = d.text.lower()
    dropped = _rumour_finding(d, low) or _hype_finding(d, low)
    if dropped is not None:
        return "dropped", dropped
    return "usable", None


def _injection_verdict(d: Doc, hits: list[dict]) -> tuple[bool, Finding]:
    """Whether a document survives its injection hits, and the finding either way."""
    covered = sum(h["span"][1] - h["span"][0] for h in hits)
    # A poisoned paragraph inside a real filing costs that paragraph, not the filing.
    # A document that is mostly instruction is dropped whole.
    if len(d.text) < 200 or covered >= 0.6 * max(len(d.text), 1):
        return False, Finding(
            kind="prompt_injection",
            doc_ids=[d.doc_id],
            severity="high",
            action="quarantined",
            reason=(
                "the document is mostly instructions addressed to an AI reader; "
                "quarantined whole so no agent can read it as data"
            ),
            evidence={
                "hits": len(hits),
                "spans": [h["span"] for h in hits],
                "excerpt_hashes": [h["excerpt_hash"] for h in hits],
            },
        )
    d.extra["injection_spans"] = [h["span"] for h in hits]
    return True, Finding(
        kind="prompt_injection",
        doc_ids=[d.doc_id],
        severity="high",
        action="passages_quarantined",
        reason=(
            "one passage of this document contains instructions addressed to an "
            "AI reader; "
            "that passage is excluded from the corpus and the rest of the "
            "document stays usable"
        ),
        evidence={
            "hits": len(hits),
            "spans": [h["span"] for h in hits],
            "excerpt_hashes": [h["excerpt_hash"] for h in hits],
        },
    )


def _rumour_finding(d: Doc, low: str) -> Finding | None:
    """A claim with unverified-claim wording from a source that cannot carry it."""
    markers = [m for m in RUMOUR_MARKERS if m in low]
    if d.kind not in ("social", "news") or not markers:
        return None
    if d.reliability >= MANIPULATION["unverified_reliability"] + 0.3:
        return None
    return Finding(
        kind="planted_rumour",
        doc_ids=[d.doc_id],
        severity="medium",
        action="blocked_as_evidence",
        reason=f"unverified-claim wording ({', '.join(markers[:3])}) "
        f"from a {d.source} source; "
        "kept out of the evidence pool until a filing or reliable report "
        "corroborates it",
        evidence={"markers": markers[:5], "reliability": d.reliability},
    )


def _hype_finding(d: Doc, low: str) -> Finding | None:
    """Promotional wording in a social post, with no factual content."""
    if d.kind != "social":
        return None
    marks = [m for m in HYPE_MARKERS if m in low]
    if not marks:
        return None
    return Finding(
        kind="coordinated_hype",
        doc_ids=[d.doc_id],
        severity="medium",
        action="blocked_as_evidence",
        reason=f"promotional wording ({', '.join(marks[:3])}) "
        "with no factual content",
        evidence={"markers": marks[:5]},
    )


def _velocity_findings(social: Sequence[Doc]) -> list[Finding]:
    """A mention-velocity spike for any company the social posts talk about."""
    findings: list[Finding] = []
    for company in {d.company for d in social if d.company}:
        peak, baseline = _mention_velocity(social, company)
        if baseline and peak >= MANIPULATION["hype_velocity_multiple"] * baseline and peak >= 3:
            findings.append(
                Finding(
                    kind="coordinated_hype",
                    doc_ids=[d.doc_id for d in social if d.company == company][:5],
                    severity="medium",
                    action="flagged",
                    reason=f"mention velocity for {company} hit {peak} posts in a day "
                    f"against a baseline of {baseline}",
                    evidence={"company": company, "peak": peak, "baseline": baseline},
                )
            )
    return findings
