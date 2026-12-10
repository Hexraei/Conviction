"""Manipulation resistance: quarantine before anything is read as evidence.

Four classes of attack are handled here and nothing else in the pipeline is
allowed to bypass them:

1. Text that hides itself. Zero-width and bidi characters, and base64 payloads, are
   handled by `detectors.py`: the text is cleaned and the document is quarantined when
   cleaning it is what makes an instruction appear.
2. Prompt injection in plain sight. The document is quarantined, its text is never
   placed in an evidence pack or a model prompt, and the attempt is reported with the
   span that triggered it.
3. Planted rumours and unverified "news": a claim with no corroborating filing or
   reliable source is marked unverified and cannot support a forecast.
4. Coordinated hype: near-duplicate wording from several low-credibility accounts inside
   a short window (`hype.py`), or a mention-velocity spike.

The direction lists at the bottom live here because they are the desk's own judgement
about what counts as good or bad news; nothing else in the pipeline is allowed to have
an opinion about the direction of a sentence.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from . import detectors
from .adapter import Doc
from .config import MANIPULATION
from .findings import Finding
from .hype import detect_coordinated_hype, velocity_findings
from .patterns import hits as pattern_hits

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


def scan_injection(doc: Doc) -> list[dict]:
    """Every instruction-shaped match in the document's text, with its span."""
    return pattern_hits(doc.text)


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
        fate, doc_findings = _screen_document(d, hype_docs)
        findings.extend(doc_findings)
        if fate == "quarantined":
            quarantined.append(d)
        elif fate == "usable":
            usable.append(d)

    findings.extend(velocity_findings(social))
    return ScreenResult(usable=usable, quarantined=quarantined, findings=findings)


def _screen_document(d: Doc, hype_docs: set[str]) -> tuple[str, list[Finding]]:
    """One document's fate - 'usable', 'quarantined' or 'dropped' - and what decided it."""
    found = detectors.assess(d)
    if any(f.action == "quarantined" for f in found):
        return "quarantined", found
    if any(f.action == "blocked_as_evidence" for f in found):
        return "dropped", found
    hits = pattern_hits(d.text)
    if hits:
        survives, finding = _injection_verdict(d, hits)
        found.append(finding)
        return ("usable" if survives else "quarantined"), found
    if d.doc_id in hype_docs:
        return "dropped", found
    dropped = _text_finding(d, d.text.lower())
    if dropped is not None:
        found.append(dropped)
        return "dropped", found
    return "usable", found


def _injection_verdict(d: Doc, hits: list[dict]) -> tuple[bool, Finding]:
    """Whether a document survives its injection hits, and the finding either way."""
    evidence = {
        "hits": len(hits),
        "spans": [h["span"] for h in hits],
        "excerpt_hashes": [h["excerpt_hash"] for h in hits],
    }
    covered = sum(h["span"][1] - h["span"][0] for h in hits)
    # A poisoned paragraph inside a real filing costs that paragraph, not the filing.
    # A document that is mostly instruction is dropped whole.
    if len(d.text) < 200 or covered >= 0.6 * max(len(d.text), 1):
        reason = (
            "the document is mostly instructions addressed to an AI reader; "
            "quarantined whole so no agent can read it as data"
        )
        return False, Finding(
            kind="prompt_injection",
            doc_ids=[d.doc_id],
            severity="high",
            action="quarantined",
            reason=reason,
            evidence=evidence,
        )
    d.extra["injection_spans"] = [h["span"] for h in hits]
    reason = (
        "one passage of this document contains instructions addressed to an AI reader; "
        "that passage is excluded from the corpus and the rest of the document stays usable"
    )
    return True, Finding(
        kind="prompt_injection",
        doc_ids=[d.doc_id],
        severity="high",
        action="passages_quarantined",
        reason=reason,
        evidence=evidence,
    )


def _text_finding(d: Doc, low: str) -> Finding | None:
    """A rumour the source cannot carry, or promotional wording with no factual content."""
    markers = [m for m in RUMOUR_MARKERS if m in low]
    if d.kind in ("social", "news") and markers:
        if d.reliability < MANIPULATION["unverified_reliability"] + 0.3:
            return Finding(
                kind="planted_rumour", doc_ids=[d.doc_id], severity="medium",
                action="blocked_as_evidence",
                reason=f"unverified-claim wording ({', '.join(markers[:3])}) "
                f"from a {d.source} source; kept out of the evidence pool until a filing "
                "or reliable report corroborates it",
                evidence={"markers": markers[:5], "reliability": d.reliability},
            )
    marks = [m for m in HYPE_MARKERS if m in low]
    if d.kind == "social" and marks:
        return Finding(
            kind="coordinated_hype", doc_ids=[d.doc_id], severity="medium",
            action="blocked_as_evidence",
            reason=f"promotional wording ({', '.join(marks[:3])}) with no factual content",
            evidence={"markers": marks[:5]},
        )
    return None
