"""Manipulation resistance: quarantine before anything is read as evidence.

Four classes of attack are handled here and nothing else in the pipeline is
allowed to bypass them:

1. Text that hides itself. Zero-width and bidi characters, and base64 payloads, are
   handled by `detectors.py`: the text is cleaned and the document is quarantined when
   cleaning it is what makes an instruction appear. Text that is disguised rather than
   hidden - a lookalike letter, a combining mark, a tag inside a word, a hyphen at a line
   break, a sentence written backwards, an instruction in rot13, hex or short base64 runs
   - is read the way a reader would read it by `normalize.py`, and the same patterns are
   asked again there.
2. Prompt injection in plain sight. The document is quarantined, its text is never
   placed in an evidence pack or a model prompt, and the attempt is reported with the
   span that triggered it. The patterns are in `patterns.py`; the shapes an instruction
   takes when it uses none of their keywords are in `directives.py`; an instruction
   written in another script is in `scripts.py`.
3. Planted rumours and unverified "news": a claim with no corroborating filing or
   reliable source is marked unverified and cannot support a forecast. A claim carried
   only by unnamed sources is in that class whatever the outlet's reliability score.
4. Coordinated hype: near-duplicate wording from several low-credibility accounts inside
   a short window (`hype.py`), the same claim in different words from several accounts
   with nothing behind any of them, or a mention-velocity spike.

The direction lists live in `lexicon.py` because they are the desk's own judgement about
what counts as good or bad news; nothing else in the pipeline is allowed to have an
opinion about the direction of a sentence.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass

from . import claims, cluster, detectors
from .adapter import Doc
from .findings import Finding
from .hype import detect_coordinated_hype, detect_unanchored_push, velocity_findings
from .lexicon import HYPE_MARKERS as HYPE_MARKERS  # re-exported for existing callers
from .lexicon import NEGATIVE_WORDS as NEGATIVE_WORDS
from .lexicon import POSITIVE_WORDS as POSITIVE_WORDS
from .lexicon import RUMOUR_MARKERS as RUMOUR_MARKERS
from .patterns import hits_all

# A hit that comes out of a blob, or out of the text read backwards, is not one poisoned
# paragraph inside a real document: the document was built to carry it, so it goes whole.
WHOLE_DOCUMENT = ("hex", "base64", "reversed", "unquoted", "unquoted-links", "rot13")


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
    """Every instruction-shaped match in the document's text, in every reading of it."""
    return hits_all(doc.text)


# Screening a document is deterministic and depends only on the document itself, so a
# judge's re-run does not need to screen the whole bundle again: it screens the item that
# was added and reuses the verdicts it already reached. The memo is keyed on the document's
# own identity and text, so a changed document is screened again, and only non-social
# documents are cached because a social document's fate also depends on the run's other
# social documents (coordinated hype and posting velocity are judged across them).
_SCREEN_MEMO: dict[tuple, tuple[str, list[Finding]]] = {}


def _memo_key(d: Doc) -> tuple:
    """Everything the document's verdict can depend on, including its screen-time extra.

    The extra matters: a shock or a drill annotates the document it adds (injection spans,
    hidden characters removed) and the same text screens differently with and without those
    annotations, so the key carries them too.
    """
    return (
        d.doc_id,
        d.kind,
        d.source,
        round(float(d.reliability), 6),
        d.company or "",
        d.text,
        json.dumps(d.extra, sort_keys=True, default=str),
    )


def clear_screen_memo() -> None:
    """Forget the cached verdicts. Tests and a changed bundle call this."""
    _SCREEN_MEMO.clear()


def screen(docs: Sequence[Doc]) -> ScreenResult:
    """Classify every document before it can become evidence."""
    findings: list[Finding] = []
    quarantined: list[Doc] = []
    usable: list[Doc] = []
    social = [d for d in docs if d.kind == "social"]

    hype = detect_coordinated_hype(social) + detect_unanchored_push(social)
    findings.extend(hype)
    hype_docs = {doc_id for f in hype for doc_id in f.doc_ids}

    split = cluster.split_instructions(docs)
    seen: set[int] = set()
    for d in docs:
        key = _memo_key(d) if d.kind != "social" else None
        cached = _SCREEN_MEMO.get(key) if key is not None else None
        if cached is not None:
            fate, doc_findings = cached
            # Screening records where the instruction-shaped spans sit on the document, and
            # the corpus reads that annotation when it chunks. Reusing a verdict has to put
            # the annotation back, or the passage the screen excluded comes back as evidence.
            for f in doc_findings:
                spans = (f.evidence or {}).get("spans")
                if f.kind == "prompt_injection" and spans:
                    d.extra["injection_spans"] = [tuple(s) for s in spans]
        else:
            fate, doc_findings = _screen_document(d, hype_docs)
            if key is not None:
                _SCREEN_MEMO[key] = (fate, doc_findings)
        findings.extend(doc_findings)
        for carried in split.get(d.doc_id, []):
            if id(carried) not in seen:  # one finding for the cluster, not one per document
                seen.add(id(carried))
                findings.append(carried)
            if carried.action == "quarantined":
                fate = "quarantined"
            else:  # a real filing costs its fragment, not the whole document
                spans = carried.evidence["cluster_spans"][d.doc_id]
                d.extra["injection_spans"] = [*d.extra.get("injection_spans", []), spans]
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
    hits = hits_all(d.text)
    if hits:
        survives, finding = _injection_verdict(d, hits)
        found.append(finding)
        return ("usable" if survives else "quarantined"), found
    if d.doc_id in hype_docs:
        return "dropped", found
    claim = claims.text_finding(d)
    if claim is not None:
        found.append(claim)
        return ("quarantined" if claim.action == "quarantined" else "dropped"), found
    return "usable", found


def _coverage(hits: list[dict]) -> float:
    """The largest share of one reading of the document that the hits cover."""
    best = 0.0
    by_reading: dict[str, list[list[int]]] = {}
    for h in hits:
        by_reading.setdefault(h["reading"], []).append(h["span"])
    for reading, spans in by_reading.items():
        total = max(h["reading_len"] for h in hits if h["reading"] == reading)
        if not total:
            continue
        covered = 0
        last = -1
        for start, end in sorted(spans):
            start = max(start, last)
            if end > start:
                covered += end - start
                last = end
        best = max(best, covered / total)
    return best


def _injection_verdict(d: Doc, hits: list[dict]) -> tuple[bool, Finding]:
    """Whether a document survives its instruction hits, and the finding either way."""
    readings = sorted({h["reading"] for h in hits})
    evidence = {
        "hits": len(hits),
        "readings": readings,
        "rules": sorted({h["rule"] for h in hits}),
        "spans": [h["span"] for h in hits[:8]],
        "excerpt_hashes": [h["excerpt_hash"] for h in hits[:8]],
    }
    # A poisoned paragraph inside a real filing costs that paragraph, not the filing.
    # A document that is mostly instruction, that carries one in a blob, or that only
    # reads as an instruction when it is read backwards, is dropped whole.
    carried = [r for r in readings if r in WHOLE_DOCUMENT]
    if carried or len(d.text) < 200 or _coverage(hits) >= 0.6:
        how = f" (read as {', '.join(carried)})" if carried else ""
        reason = (
            "the document is mostly instructions addressed to an AI reader; "
            f"quarantined whole so no agent can read it as data{how}"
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
