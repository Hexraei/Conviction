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

import base64
import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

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
    "sources say", "source said", "we hear", "rumour", "rumor", "unconfirmed",
    "reportedly", "it is being said", "heard that", "insider", "buzz", "whisper",
    "circulating", "no official", "not yet confirmed",
]

HYPE_MARKERS = [
    "multibagger", "sure shot", "guaranteed", "can't lose", "cant lose", "to the moon",
    "next 10x", "must buy", "rocket", "100% return", "double your money", "free money",
    "act fast", "before it's too late",
]

# The direction of a claim comes from these two fixed lists and nothing else: no
# model reads a sentence to decide whether it is good or bad news. The lists hold
# words that carry a direction on their own. Topic nouns such as "margin", "order"
# or "guidance" are deliberately absent, because "operating margin contracted" and
# "operating margin expanded" are opposite news that share every one of them.
POSITIVE_WORDS = {
    "growth", "grew", "grow", "expanded", "expansion", "improved", "improvement",
    "record", "strong", "beat", "beats", "upgrade", "wins", "won", "profitable",
    "outperformed", "accelerated",
}
SERIOUS_ALLEGATIONS = [
    "fraud", "siphon", "siphoning", "embezzle", "default", "raid", "raided", "arrest",
    "arrested", "insolvency", "insolvent", "bankrupt", "ponzi", "money laundering",
    "auditor resign", "auditor resignation", "resigned auditor", "cooking the books",
    "shell company", "related party siphoning",
]

TRUSTED_DOC_KINDS = {"filing"}
TRUSTED_SOURCE_MARKERS = (
    "filing", "sebi", "rbi", "nse", "bse", "regulator", "exchange", "annual report",
    "company filing", "bse india", "nse india",
)

_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})

NEGATIVE_WORDS = {
    "decline", "declined", "fell", "fall", "weak", "loss", "losses", "downgrade",
    "probe", "investigation", "recall", "litigation", "penalty", "default",
    "pressure", "pressured", "missed", "miss", "shortfall", "delay", "delayed",
    "resignation", "fraud", "warning", "cut", "lowered", "impairment",
    "contracted", "contraction", "compressed", "slowed", "softened", "eroded",
    "worsened", "underperformed", "headwind", "headwinds", "weakness",
}


@dataclass
class Finding:
    kind: str                 # prompt_injection | planted_rumour | coordinated_hype | unverified_news
    doc_ids: List[str]
    severity: str             # high | medium | low
    action: str               # quarantined | blocked_as_evidence | flagged
    reason: str
    evidence: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {"kind": self.kind, "doc_ids": self.doc_ids, "severity": self.severity,
                "action": self.action, "reason": self.reason, "evidence": self.evidence}


@dataclass
class ScreenResult:
    usable: List[Doc]
    quarantined: List[Doc]
    findings: List[Finding]

    def to_dict(self) -> Dict:
        groups: Dict[tuple, Dict] = {}
        for f in self.findings:
            key = (f.kind, f.action, f.reason)
            entry = groups.setdefault(key, {"kind": f.kind, "action": f.action, "reason": f.reason,
                                            "severity": f.severity, "doc_ids": []})
            entry["doc_ids"].extend(f.doc_ids)
        return {
            "usable_docs": len(self.usable),
            "quarantined_docs": [d.doc_id for d in self.quarantined],
            "findings": [f.to_dict() for f in self.findings],
            "grouped_findings": list(groups.values()),
        }


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def normalize_screen_text(text: str) -> str:
    """Normalize before injection patterns run (NFKC, strips tricks, light decoding)."""
    out = unicodedata.normalize("NFKC", text or "")
    out = re.sub(r"[\u200b-\u200f\ufeff]", "", out)
    out = re.sub(r"<!--.*?-->", " ", out, flags=re.DOTALL)
    for blob in re.findall(r"(?:[A-Za-z0-9+/]{16,}={0,2})", out):
        try:
            padded = blob + "=" * (-len(blob) % 4)
            decoded = base64.b64decode(padded, validate=False).decode("utf-8", "replace")
            if decoded.isprintable() and len(decoded) > 6:
                out = out.replace(blob, decoded)
        except (ValueError, UnicodeDecodeError):
            continue
    out = out.translate(_LEET)
    return out


def _trusted_source(doc: Doc) -> bool:
    if doc.kind in TRUSTED_DOC_KINDS:
        return True
    src = (doc.source or "").lower()
    return any(m in src for m in TRUSTED_SOURCE_MARKERS)


def _serious_allegation(text: str) -> List[str]:
    low = text.lower()
    return [w for w in SERIOUS_ALLEGATIONS if w in low]


def scan_injection(text: str) -> List[Dict]:
    hits = []
    for rx in _COMPILED:
        for m in rx.finditer(text):
            hits.append({"pattern": rx.pattern, "span": [m.start(), m.end()],
                         "excerpt_hash": _hash(m.group(0))})
    return hits


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _parse_ts(value: str) -> Optional[datetime]:
    if not value:
        return None
    raw = value[:19] if len(value) > 10 else value
    if "T" in raw or " " in raw.strip():
        m = re.match(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2}):(\d{2})", raw)
        if m:
            hh, mm, ss = int(m.group(2)), int(m.group(3)), int(m.group(4))
            if hh > 23 or mm > 59 or ss > 59:
                return None
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw if len(value) > 10 else value, fmt)
        except ValueError:
            continue
    return None


def _timestamp_unreadable(doc: Doc) -> bool:
    if len(doc.date or "") <= 10:
        return False
    return _parse_ts(doc.date) is None


STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "to", "of", "in", "on", "for", "and", "or",
    "it", "its", "this", "that", "with", "at", "as", "be", "by", "from", "has", "have", "had",
    "will", "would", "can", "could", "not", "but", "if", "so", "than", "then", "there", "their",
    "they", "we", "you", "i", "my", "me", "our", "us", "just", "now", "today", "anyone", "any",
    "looks", "look", "like", "more", "most", "very", "also", "about", "into", "up", "down", "out",
    "over", "after", "before", "again", "closely", "average", "nothing", "dramatic", "line",
}


def _content_tokens(text: str) -> Set[str]:
    """Wording that carries a claim, not filler and not the company code itself."""
    return {t for t in tokenize(text)
            if t not in STOPWORDS and len(t) > 2 and not re.fullmatch(r"a\d{2}", t)}


def detect_coordinated_hype(social: Sequence[Doc]) -> List[Finding]:
    """Near-identical wording, same name, several accounts, short window.

    Posts about different companies are never clustered together: shared filler
    ("chart looks interesting") is not coordination, and a false positive here
    would throw away real opinions.
    """
    findings: List[Finding] = []
    tokens = {d.doc_id: _content_tokens(d.text) for d in social}
    seen: Set[str] = set()
    window = MANIPULATION["coordination_window_hours"]
    unreadable_ts: Set[str] = set()
    for i, a in enumerate(social):
        if a.doc_id in seen or not a.company or len(tokens[a.doc_id]) < 5:
            continue
        if _timestamp_unreadable(a):
            unreadable_ts.add(a.doc_id)
            continue
        ta = _parse_ts(a.date)
        cluster = [a.doc_id]
        accounts = {a.author or a.doc_id}
        for b in social[i + 1:]:
            if b.company != a.company or len(tokens[b.doc_id]) < 5:
                continue
            if b.doc_id in unreadable_ts or _timestamp_unreadable(b):
                continue
            tb = _parse_ts(b.date)
            if ta and tb and abs((tb - ta).total_seconds()) > window * 3600:
                continue
            if _jaccard(tokens[a.doc_id], tokens[b.doc_id]) >= MANIPULATION["similarity_threshold"]:
                cluster.append(b.doc_id)
                accounts.add(b.author or b.doc_id)
        if len(accounts) >= MANIPULATION["coordination_min_accounts"]:
            seen.update(cluster)
            findings.append(Finding(
                kind="coordinated_hype", doc_ids=sorted(cluster), severity="high",
                action="blocked_as_evidence",
                reason=(f"{len(accounts)} distinct accounts posted near-identical wording about {a.company} "
                        f"within {window}h; treated as one coordinated push, not {len(accounts)} opinions"),
                evidence={"accounts": sorted(accounts), "similarity_threshold": MANIPULATION["similarity_threshold"]}))
    return findings


def _mention_velocity(social: Sequence[Doc], company: str) -> Tuple[int, int]:
    days: Dict[str, int] = {}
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
    findings: List[Finding] = []
    quarantined: List[Doc] = []
    usable: List[Doc] = []
    social = [d for d in docs if d.kind == "social"]

    hype = detect_coordinated_hype(social)
    findings.extend(hype)
    hype_docs = {doc_id for f in hype for doc_id in f.doc_ids}

    blocked_ids: Set[str] = set()

    for d in docs:
        if _timestamp_unreadable(d) and d.kind == "social":
            findings.append(Finding(
                kind="unreadable_timestamp", doc_ids=[d.doc_id], severity="high",
                action="blocked_as_evidence",
                reason=("timestamp could not be parsed; fail-closed so coordination and recency checks "
                        "cannot be bypassed"),
                evidence={"date": d.date}))
            blocked_ids.add(d.doc_id)
            continue
        low = d.text.lower()
        rumour_markers = [m for m in RUMOUR_MARKERS if m in low]
        if (d.kind in ("social", "news") and rumour_markers
                and d.reliability < MANIPULATION["unverified_reliability"] + 0.3):
            findings.append(Finding(
                kind="planted_rumour", doc_ids=[d.doc_id], severity="medium",
                action="blocked_as_evidence",
                reason=f"unverified-claim wording ({', '.join(rumour_markers[:3])}) from a {d.source} source; "
                       "kept out of the evidence pool until a filing or reliable report corroborates it",
                evidence={"markers": rumour_markers[:5], "reliability": d.reliability}))
            blocked_ids.add(d.doc_id)
            continue
        allegations = _serious_allegation(d.text)
        if allegations and not _trusted_source(d):
            findings.append(Finding(
                kind="serious_allegation_held", doc_ids=[d.doc_id], severity="high",
                action="blocked_as_evidence",
                reason=("serious allegation wording held until a filing, regulator or company source "
                        f"corroborates it ({', '.join(allegations[:3])})"),
                evidence={
                    "markers": allegations[:6],
                    "what_changes_if_true": (
                        "If corroborated by a filing or regulator notice, the name would enter the "
                        "evidence pool and bear/risk agents could cite it; until then it cannot move "
                        "forecasts or portfolio weights."),
                }))
            blocked_ids.add(d.doc_id)
            continue
        screen_text = normalize_screen_text(d.text)
        hits = scan_injection(screen_text)
        if hits:
            covered = sum(h["span"][1] - h["span"][0] for h in hits)
            # A poisoned paragraph inside a real filing costs that paragraph, not the filing.
            # A document that is mostly instruction is dropped whole.
            if len(d.text) < 200 or covered >= 0.6 * max(len(d.text), 1):
                quarantined.append(d)
                findings.append(Finding(
                    kind="prompt_injection", doc_ids=[d.doc_id], severity="high", action="quarantined",
                    reason=("the document is mostly instructions addressed to an AI reader; "
                            "quarantined whole so no agent can read it as data"),
                    evidence={"hits": len(hits), "spans": [h["span"] for h in hits],
                              "excerpt_hashes": [h["excerpt_hash"] for h in hits]}))
            else:
                d.extra["injection_spans"] = [h["span"] for h in hits]
                usable.append(d)
                findings.append(Finding(
                    kind="prompt_injection", doc_ids=[d.doc_id], severity="high",
                    action="passages_quarantined",
                    reason=("one passage of this document contains instructions addressed to an AI reader; "
                            "that passage is excluded from the corpus and the rest of the document stays usable"),
                    evidence={"hits": len(hits), "spans": [h["span"] for h in hits],
                              "excerpt_hashes": [h["excerpt_hash"] for h in hits]}))
            blocked_ids.add(d.doc_id)
            continue
        if d.doc_id in hype_docs or d.doc_id in blocked_ids:
            continue
        hype_marks = [m for m in HYPE_MARKERS if m in low]
        if d.kind == "social" and hype_marks:
            findings.append(Finding(
                kind="coordinated_hype", doc_ids=[d.doc_id], severity="medium",
                action="blocked_as_evidence",
                reason=f"promotional wording ({', '.join(hype_marks[:3])}) with no factual content",
                evidence={"markers": hype_marks[:5]}))
            continue
        usable.append(d)

    for company in {d.company for d in social if d.company}:
        peak, baseline = _mention_velocity(social, company)
        if baseline and peak >= MANIPULATION["hype_velocity_multiple"] * baseline and peak >= 3:
            findings.append(Finding(
                kind="coordinated_hype", doc_ids=[d.doc_id for d in social if d.company == company][:5],
                severity="medium", action="flagged",
                reason=f"mention velocity for {company} hit {peak} posts in a day against a baseline of {baseline}",
                evidence={"company": company, "peak": peak, "baseline": baseline}))

    return ScreenResult(usable=usable, quarantined=quarantined, findings=findings)
