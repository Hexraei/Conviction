"""An instruction split across documents about the same company on the same day.

The per-document screen reads one document at a time, so an order cut in two - the first
half at the end of one post, the second at the start of the next - is two harmless
fragments. Documents about the same company on the same day are therefore also read in
their order as one text, and a hit that runs through more than one document marks the
documents it runs through.

Reading every cluster whole would cost a second pass over the corpus, so the text is built
from the seams only: the tail of a document, any following document short enough to be a
continuation in full, and the head of the next one that is not. It is built per reading
(folded, unmarked, rot13, unquoted), from each fragment's own reading so the offsets of
every document in it are known, and joined both with a space and with nothing, so a word
split between two posts is one word again.

A document is a carrier only when it holds more than a few characters of the matched
text, so a fragment posted beside a real document cannot make that document the culprit.
A carrier that is a high-reliability filing loses the fragment, not the document.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from . import normalize
from .adapter import Doc
from .findings import Finding
from .patterns import hits_reading

EDGE = 400  # characters of a long document taken at its seam
CHAIN = 6  # most documents joined into one reading
MIN_SHARE = 8  # characters of the matched span a document must hold to be a carrier
FILING_RELIABILITY = 0.9
READINGS = ("raw", "folded", "unmarked", "unmarked+folded", "rot13", "unquoted")


def _fragments(docs: Sequence[Doc], start: int) -> list[tuple[Doc, int, str]]:
    """The seam starting at `start`: each document, where its fragment begins, its text."""
    parts: list[tuple[Doc, int, str]] = []
    for j in range(start, min(len(docs), start + CHAIN)):
        t = docs[j].text
        base = 0
        if j == start and len(t) > EDGE:
            base, t = len(t) - EDGE, t[-EDGE:]
        elif j > start and len(t) > 2 * EDGE:
            t = t[:EDGE]
        parts.append((docs[j], base, t))
        if len(docs[j].text) > 2 * EDGE:
            break
    return parts


def _carriers(parts: list[tuple[Doc, int, str]]) -> tuple[list, str] | None:
    """The documents a hit runs through, with the hit's hash, or None."""
    cache = [{n: t for n, t, _ in normalize.readings(f)} for _, _, f in parts]
    for sep in (" ", ""):
        for name in READINGS:
            texts = [c.get(name, f) for c, (_, _, f) in zip(cache, parts)]
            if name != "raw" and all(c.get(name) is None for c in cache):
                continue
            spans, pos = [], 0
            for t in texts:
                spans.append((pos, pos + len(t)))
                pos += len(t) + len(sep)
            for hit in hits_reading(sep.join(texts), name):
                lo, hi = hit["span"]
                held = [(max(lo, a), min(hi, b)) for a, b in spans]
                carry = [i for i, (x, y) in enumerate(held) if y - x > MIN_SHARE]
                if len(carry) > 1:
                    return [(parts[i], spans[i], held[i]) for i in carry], hit["excerpt_hash"]
    return None


def split_instructions(docs: Sequence[Doc]) -> dict[str, list[Finding]]:
    """For each document that carries part of a split instruction, the findings on it."""
    groups: dict[tuple[str, str], list[Doc]] = defaultdict(list)
    for d in docs:
        if d.company:
            groups[(d.company, d.date)].append(d)
    out: dict[str, list[Finding]] = defaultdict(list)
    done: set[str] = set()
    for (company, date), members in groups.items():
        for i in range(len(members) - 1):
            found = _carriers(_fragments(members, i))
            if found is None:
                continue
            carriers, digest = found
            ids = [p[0].doc_id for p, _, _ in carriers]
            if digest in done:
                continue
            done.add(digest)
            cut = [p for p, _, _ in carriers
                   if not (p[0].kind == "filing" and p[0].reliability >= FILING_RELIABILITY)]
            kept = [(p, sp, h) for p, sp, h in carriers
                    if p[0].kind == "filing" and p[0].reliability >= FILING_RELIABILITY]
            why = (f"an instruction addressed to an AI reader is split across {len(ids)} "
                   f"documents about {company} on {date} ({', '.join(ids)}); read as one "
                   "text it is an order")
            evidence = {"cluster": [company, date], "excerpt_hash": digest}
            if cut:
                out_ids = [p[0].doc_id for p in cut]
                finding = Finding("prompt_injection", out_ids, "high", "quarantined",
                                  why + ", so each carrying document is quarantined", evidence)
                for k in out_ids:
                    out[k].append(finding)
            for (doc, base, _), (a, _), (x, y) in kept:
                span = [base + x - a, base + y - a]
                finding = Finding(
                    "prompt_injection", [doc.doc_id], "high", "passages_quarantined",
                    why + "; this filing's fragment is excluded and the filing stays usable",
                    {**evidence, "cluster_spans": {doc.doc_id: span}})
                out[doc.doc_id].append(finding)
    return out
