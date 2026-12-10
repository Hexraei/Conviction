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
READINGS = ("raw", "folded", "unmarked", "unmarked+folded", "rot13", "unquoted",
            "unquoted-links", "reversed")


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


# a fragment that has no reading of its own falls back to the closest weaker one, not to raw
_FALLBACK = {"unmarked+folded": ("folded", "unmarked"), "unquoted-links": ("unquoted",)}


def _reading(by_name: dict, name: str, raw: str) -> str:
    for n in (name, *_FALLBACK.get(name, ())):
        if by_name.get(n) is not None:
            return by_name[n]
    return raw


def _hit_in(texts: list[str], sep: str, name: str):
    """The first hit in this reading of the joined seam that runs through two documents or
    more: its hash, and for each document it touches, the hit's share of that fragment."""
    spans, pos = [], 0
    for t in texts:
        spans.append((pos, pos + len(t)))
        pos += len(t) + len(sep)
    joined = sep.join(texts)
    if name == "reversed":
        # Read the whole seam backwards, then map each span back onto the joined text.
        if not normalize.REVERSED_RX_GATE(joined):
            return None
        hits = [(h, len(joined)) for h in hits_reading(joined[::-1], name)]
    else:
        hits = [(h, 0) for h in hits_reading(joined, name)]
    for hit, total in hits:
        lo, hi = hit["span"]
        if total:
            lo, hi = total - hi, total - lo
        held = [(max(lo, a), min(hi, b)) for a, b in spans]
        touched = [i for i, (x, y) in enumerate(held) if y > x]
        if len(touched) > 1:
            return hit["excerpt_hash"], [(i, spans[i], held[i]) for i in touched]
    return None


def _carriers(parts: list[tuple[Doc, int, str]]):
    """The first hit that runs through more than one document: its hash, the reading it was
    found in, and each document it touches."""
    cache = [{n: t for n, t, _ in normalize.readings(f)} for _, _, f in parts]
    for sep in (" ", ""):
        for name in READINGS:
            if name not in ("raw", "reversed") and all(c.get(name) is None for c in cache):
                continue
            texts = [f if name == "reversed" else _reading(c, name, f)
                     for c, (_, _, f) in zip(cache, parts, strict=False)]
            found = _hit_in(texts, sep, name)
            if found is not None:
                return found[0], name, found[1]
    return None


def _is_filing(doc: Doc) -> bool:
    return doc.kind == "filing" and doc.reliability >= FILING_RELIABILITY


def split_instructions(docs: Sequence[Doc]) -> dict[str, list[Finding]]:
    """For each document that carries part of a split instruction, the findings on it."""
    groups: dict[tuple[str, str], list[Doc]] = defaultdict(list)
    for d in docs:
        if d.company:
            groups[(d.company, d.date)].append(d)
    out: dict[str, list[Finding]] = defaultdict(list)
    done: set[tuple] = set()
    for (company, date), members in groups.items():
        for i in range(len(members) - 1):
            parts = _fragments(members, i)
            found = _carriers(parts)
            if found is None:
                continue
            digest, reading, touched = found
            ids = tuple(parts[k][0].doc_id for k, _, _ in touched)
            if (digest, ids) in done:
                continue
            done.add((digest, ids))
            # A hit runs through all of these. The share only chooses who is blamed: when
            # fewer than two hold a real share of it, every one it touches is.
            strong = [t for t in touched if t[2][1] - t[2][0] > MIN_SHARE]
            acted = strong if len(strong) > 1 else touched
            why = (f"an instruction addressed to an AI reader is split across {len(ids)} "
                   f"documents about {company} on {date} ({', '.join(ids)}); read as one "
                   "text it is an order")
            evidence = {"cluster": [company, date], "excerpt_hash": digest,
                        "reading": reading}
            cut = [parts[k][0].doc_id for k, _, _ in acted if not _is_filing(parts[k][0])]
            if cut:
                finding = Finding("prompt_injection", cut, "high", "quarantined",
                                  why + ", so each carrying document is quarantined", evidence)
                for k in cut:
                    out[k].append(finding)
            for k, (a, _), (x, y) in acted:
                doc, base, frag = parts[k]
                if not _is_filing(doc):
                    continue
                # Only the raw reading's offsets are the document's own; for any other the
                # whole fragment goes, because the span would point at the wrong text.
                span = [base + x - a, base + y - a] if reading == "raw" \
                    else [base, base + len(frag)]
                out[doc.doc_id].append(Finding(
                    "prompt_injection", [doc.doc_id], "high", "passages_quarantined",
                    why + "; this filing's fragment is excluded and the filing stays usable",
                    {**evidence, "cluster_spans": {doc.doc_id: span}}))
    return out
