"""An instruction split across documents about the same company on the same day.

The per-document screen reads one document at a time, so an order cut in two - the first
half at the end of one post, the second at the start of the next - is two harmless
fragments. Documents about the same company on the same day are therefore also read in
their order as one text, and a hit that crosses a document boundary quarantines the
documents it runs through.

Reading every cluster whole would cost a second pass over the corpus, so the text is built
from the seams only: the tail of a document, any following document short enough to be a
continuation in full, and the head of the next one that is not. That is where a split
instruction has to be, and it keeps the cost proportional to the clusters, not the text.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from .adapter import Doc
from .findings import Finding
from .patterns import hits_all

EDGE = 400  # characters of a long document taken at its seam
CHAIN = 6  # most documents joined into one reading


def _window(docs: Sequence[Doc], start: int) -> tuple[str, list[tuple[int, int, str]]]:
    """The text of the seam starting at `start`, and where each document sits in it."""
    parts: list[tuple[int, int, str]] = []
    text = ""
    for j in range(start, min(len(docs), start + CHAIN)):
        t = docs[j].text
        if j == start:
            t = t[-EDGE:]
        elif len(t) > 2 * EDGE:
            t = t[:EDGE]
        text += (" " if text else "") + t
        parts.append((len(text) - len(t), len(text), docs[j].doc_id))
        if len(docs[j].text) > 2 * EDGE:
            break
    return text, parts


def split_instructions(docs: Sequence[Doc]) -> dict[str, Finding]:
    """The documents that carry one instruction between them, each with its finding."""
    groups: dict[tuple[str, str], list[Doc]] = defaultdict(list)
    for d in docs:
        if d.company:
            groups[(d.company, d.date)].append(d)
    out: dict[str, Finding] = {}
    for (company, date), members in groups.items():
        for i in range(len(members) - 1):
            text, parts = _window(members, i)
            hit = next((h for h in hits_all(text) if h["reading"] == "raw"
                        and sum(a < h["span"][1] and h["span"][0] < b for a, b, _ in parts) > 1),
                       None)
            if hit is None:
                continue
            ids = [k for a, b, k in parts if a < hit["span"][1] and hit["span"][0] < b]
            finding = Finding(
                kind="prompt_injection",
                doc_ids=ids,
                severity="high",
                action="quarantined",
                reason=(
                    f"an instruction addressed to an AI reader is split across {len(ids)} "
                    f"documents about {company} on {date} ({', '.join(ids)}); read as one "
                    "text it is an order, so every document carrying a part is quarantined"
                ),
                evidence={"cluster": [company, date], "excerpt_hash": hit["excerpt_hash"]},
            )
            for k in ids:
                out.setdefault(k, finding)
    return out
