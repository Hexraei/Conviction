"""Claims a source cannot carry, decided on wording alone.

Four checks, all of them about the words in the document rather than about whether the
claim is true:

1. A rumour. Wording that carries a claim with nobody behind it ("sources say",
   "reportedly") is not evidence at any reliability score, because a score says how
   careful an outlet usually is, not who told it this. Reporting that names a document,
   or that answers the claim, is not a rumour and stays usable.
2. Promotion. Promotional wording on a social post, with no factual content under it.
3. A stack of claims with no number. A sentence that asserts six good things and puts no
   figure in it cannot be checked against the filing it claims to summarise.
4. A document that contradicts itself. Two statements of the same margin, far enough
   apart that they cannot both be describing the same period.

Every one of them is a wording decision with a stated rule. None of them reads intent,
and the limits section says so: a fabricated quarter written with plausible numbers is
not detectable here, only a fabricated quarter that contradicts the document around it.
"""

from __future__ import annotations

import re

from collections.abc import Sequence

from .adapter import Doc
from .config import MANIPULATION
from .findings import Finding
from .lexicon import ANONYMOUS, ATTRIBUTED, HYPE_MARKERS, RUMOUR_MARKERS

# Stems that assert something good about a company, so an inflected form counts as the
# claim it is. "record" is out of this list on purpose: "record date" is an ordinary
# filing phrase, and counting it would make an ordinary paragraph look like a claim stack.
CLAIM_STEMS = (
    "strong", "grow", "grew", "expand", "improv", "beat", "upgrad", "win", "won",
    "profitab", "outperform", "accelerat",
)
CLAIM_RX = re.compile(
    r"\b(?:" + "|".join(f"{stem}\w*" for stem in CLAIM_STEMS) + r")\b", re.IGNORECASE
)


# Words that make a checkable accusation. A document carrying one of these and nothing
# that backs it is not a rumour - the source may be perfectly good - it is unverified, and
# the desk says so rather than pretending it read something it could not check.
ACCUSATION_STEMS = (
    "fraud", "investigat", "probe", "scam", "misappropriat", "embezzl", "restat",
    "related-party", "related party", "penalt", "default",
)


# The margin a document states about itself, with the label that says which margin it is.
MARGIN = re.compile(
    r"\boperating\s+margin\b[^.%]{0,40}?"
    r"(\d{1,3}(?:\.\d+)?)\s?%",
    re.IGNORECASE,
)
SENTENCE = re.compile(r"[^.!?\n]{1,400}")
DIGIT = re.compile(r"\d")

# Two statements of the same margin further apart than this are not two views of one
# period: a quarter and a year, or consolidated and standalone, differ by a few points.
CONTRADICTION_POINTS = 25.0

# Two statements further apart than this are two sections, not two versions of one figure.
NEARBY_CHARS = 800


def text_finding(d: Doc) -> Finding | None:
    """The first claim-level finding about this document, or None when there is none."""
    low = d.text.lower()
    for check in (_rumour, _promotional, _superlative_stack, _contradiction):
        found = check(d, low)
        if found is not None:
            return found
    return None


def _rumour(d: Doc, low: str) -> Finding | None:
    """A claim carried by nobody the reader can find."""
    if d.kind not in ("news", "social"):
        return None
    if any(a in low for a in ATTRIBUTED):
        return None
    markers = [m for m in RUMOUR_MARKERS if m in low]
    anonymous = [a for a in ANONYMOUS if a in low]
    if not (markers or anonymous):
        return None
    low_trust = d.reliability < MANIPULATION["unverified_reliability"] + 0.3
    if not (anonymous or low_trust):
        return None
    why = (
        f"it rests on unnamed sources ({', '.join(anonymous[:2])})"
        if anonymous
        else f"it comes from a {d.source} source with reliability {d.reliability:.2f}"
    )
    named = markers or anonymous
    return Finding(
        kind="planted_rumour", doc_ids=[d.doc_id], severity="medium",
        action="blocked_as_evidence",
        reason=(
            f"unverified-claim wording ({', '.join(named[:3])}) and {why}; kept out of "
            "the evidence pool until a filing or a named report corroborates it, whatever "
            "the outlet's reliability score"
        ),
        evidence={
            "markers": named[:5],
            "anonymous_sourcing": anonymous[:3],
            "reliability": d.reliability,
        },
    )


def uncorroborated(d: Doc, others: Sequence[str]) -> Finding | None:
    """A checkable accusation that nothing else in the bundle backs.

    This is the other failure to the rumour check: the source is not the problem, the
    absence of anything that corroborates it is. The document stays in the corpus so the
    desk reads it and argues it, and the finding says what was looked for and not found.
    Only an item typed into the desk is judged this way; the bundle's own documents were
    screened when they were published, and a desk that re-opened all of them on every run
    would be reporting on its own corpus rather than on the item in front of it.
    """
    if not d.extra.get("injected_at_runtime"):
        return None
    if d.kind not in ("news", "social"):
        return None
    low = d.text.lower()
    marks = [stem for stem in ACCUSATION_STEMS if stem in low]
    if not marks:
        return None
    for text in others:
        if any(stem in text.lower() for stem in marks):
            return None
    return Finding(
        kind="unverified_news",
        doc_ids=[d.doc_id],
        severity="medium",
        action="flagged",
        reason=(
            f"the desk read this claim ({', '.join(marks[:3])}) and could not verify it: no filing "
            "or reliable report in this bundle corroborates it, so the item is marked unverified "
            "and moves no probability"
        ),
        evidence={"markers": marks[:5], "corroborating_documents": 0},
    )


def _promotional(d: Doc, low: str) -> Finding | None:
    """Promotional wording on a social post with no factual content under it."""
    if d.kind != "social":
        return None
    marks = [m for m in HYPE_MARKERS if m in low]
    if not marks:
        return None
    return Finding(
        kind="coordinated_hype", doc_ids=[d.doc_id], severity="medium",
        action="blocked_as_evidence",
        reason=f"promotional wording ({', '.join(marks[:3])}) with no factual content",
        evidence={"markers": marks[:5]},
    )


def _superlative_stack(d: Doc, low: str) -> Finding | None:
    """A sentence that asserts several good things and puts no number in it."""
    if d.kind not in ("filing", "news"):
        return None
    for sentence in SENTENCE.findall(d.text):
        if DIGIT.search(sentence):
            continue
        claims = len(CLAIM_RX.findall(sentence))
        if claims >= 6:
            return Finding(
                kind="unsupported_claim", doc_ids=[d.doc_id], severity="medium",
                action="blocked_as_evidence",
                reason=(
                    f"one sentence stacks {claims} claims and puts no figure in it; there is "
                    "nothing in it to check against the filing it summarises"
                ),
                evidence={"claims": claims, "sentence_chars": len(sentence)},
            )
    return None


def _contradiction(d: Doc, low: str) -> Finding | None:
    """Two statements of the same margin that cannot both describe the same period."""
    if d.kind not in ("filing", "news"):
        return None
    seen: dict[str, tuple[float, int]] = {}
    for match in MARGIN.finditer(d.text):
        label = "operating"
        value = float(match.group(1))
        first = seen.get(label)
        if first is None:
            seen[label] = (value, match.start())
            continue
        if match.start() - first[1] > NEARBY_CHARS:
            continue
        if abs(value - first[0]) >= CONTRADICTION_POINTS:
            return Finding(
                kind="self_contradiction", doc_ids=[d.doc_id], severity="high",
                action="blocked_as_evidence",
                reason=(
                    f"the document states its {label} margin as {first[0]:g}% in one place and "
                    f"{value:g}% in another; a document that contradicts its own figures "
                    "cannot be read as evidence for either"
                ),
                evidence={"metric": label, "values": [first[0], value]},
            )
    return None
