"""Passage-level corpus with a small TF-IDF index.

Every passage keeps its character offsets inside its source document, so a
citation can point at a document *and* a passage *and* a span, and the verifier
can re-check the quote byte for byte.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from . import sentiment
from .adapter import Doc

_TOKEN = re.compile(r"[a-z0-9][a-z0-9%.\-]*")
_SENT = re.compile(r"[^.!?\n]+[.!?]?")


@dataclass
class Passage:
    doc_id: str
    passage_id: str
    date: str
    kind: str
    source: str
    reliability: float
    company: str | None
    text: str
    start: int
    end: int
    status: str = "usable"  # usable | quarantined | unverified
    flags: tuple[str, ...] = ()
    source_url: str | None = None
    fetched_at: str | None = None
    # Where this passage starts in the shipped document, which still holds any characters the
    # manipulation screen removed, plus where those removals sit inside the passage:
    # (offset in the passage's own text, how many characters were taken out there).
    raw_start: int | None = None
    removed: tuple[tuple[int, int], ...] = ()


@dataclass
class Sentence:
    text: str
    start: int  # offset inside the passage text
    end: int


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def split_sentences(text: str) -> list[Sentence]:
    """Sentence spans with offsets. A full stop between digits is a decimal, not a break."""
    out: list[Sentence] = []
    start = 0
    n = len(text)
    for i, ch in enumerate(text):
        if ch not in ".!?":
            continue
        prev = text[i - 1] if i else " "
        nxt = text[i + 1] if i + 1 < n else " "
        if ch == "." and prev.isdigit() and nxt.isdigit():
            continue
        if nxt in " \n\t" or i + 1 == n:
            seg = text[start : i + 1]
            stripped = seg.strip()
            if len(stripped) >= 12:
                lead = len(seg) - len(seg.lstrip())
                out.append(Sentence(stripped, start + lead, i + 1))
            start = i + 1
    tail = text[start:].strip()
    if len(tail) >= 12:
        out.append(Sentence(tail, start + (len(text[start:]) - len(text[start:].lstrip())), n))
    return out


def removed_runs(doc: Doc) -> list[tuple[int, int]]:
    """Where the screen took characters out, in the cleaned text's own coordinates."""
    out: list[tuple[int, int]] = []
    shift = 0
    for a, b in (doc.extra or {}).get("invisible_runs") or []:
        out.append((a - shift, b - a))
        shift += b - a
    return out


def _raw_index(runs: Sequence[tuple[int, int]], offset: int) -> int:
    """The offset in the shipped text for an offset in the cleaned text."""
    return offset + sum(n for at, n in runs if at <= offset)


def span_in_source(passage: Passage, start: int, end: int) -> tuple[int, int]:
    """A quote's span in the document as it shipped, not in the text the screen cleaned.

    The screen removes zero-width and bidi characters before any agent reads a document, so
    the passage offsets are offsets in the cleaned text. A reader who opens the shipped file
    slices it with the published span, so the span has to be given in the file's own
    coordinates; the characters the screen removed sit inside the span and come out again
    with the same removal the screen did.
    """
    if passage.raw_start is None:
        return passage.start + start, passage.start + end
    head = passage.raw_start + start + sum(n for at, n in passage.removed if at <= start)
    tail = passage.raw_start + end + sum(n for at, n in passage.removed if at <= end)
    return head, tail
_PROSE_VERBS = frozenset(
    """
    is are was were be been being has have had do does did will would can could may might must
    said says reported reports report expects expect expected grew grow grows grown rose rise
    rises risen fell fall falls fallen added adds noted notes remains remain remained increased
    increase increases decreased decrease decreases recorded records posted posts registered
    registers clocked clocks witnessed witnesses continues continue continued announced announces
    informed informs stated states declared declares approved approves provided provides providing
    based including includes include estimated estimates estimate plans plan planned reached
    reaches stands stood came come made make makes took take takes given gives give set sets saw
    sees seen keeps keep kept wrote writes written told tells tell thinks think believes believe
    holds hold held gains gain gained lost loses driving delivers deliver delivered underscores
    demonstrate demonstrated expand expanded investing invest reflecting reflects affirm affirms
    balancing balance resulted resulting
    """.split()
)

# Plural nouns that would otherwise pass for a verb because they end in s.
_PROSE_NOUNS = frozenset(
    """
    growth figures details business businesses sales services shares risks costs operations
    segments revenues profits charges loans deposits margins orders results holdings gains losses
    customers markets products solutions capabilities initiatives efficiencies rates volumes
    period periods quarter quarters year years months days
    """.split()
)

_TABLE_POINTER = re.compile(
    r"\btables?\s+(?:below|above|that follow)\b|\bin the table\b|\btable (?:below|above)\b", re.I
)

# Openers that mark a filing form rather than a statement about the business.
_FORM_OPENERS = (
    "particulars",
    "category:",
    "subject:",
    "name of the entity",
    "details regarding",
    "sr. no",
    "sr no",
    "annexure",
    "note:",
    "notes:",
)


def _reads_as_verb(token: str) -> bool:
    clean = re.sub(r"[^A-Za-z']", "", token).lower()
    if not clean:
        return False
    if clean in _PROSE_VERBS:
        return True
    if clean in _PROSE_NOUNS:
        return False
    if len(clean) >= 5 and (clean.endswith("ed") or clean.endswith("ing")):
        return True
    return len(clean) >= 4 and clean.endswith("s") and not clean.endswith("ss")


def reads_as_prose(text: str) -> bool:
    """Whether a quoted sentence reads as a statement rather than a table fragment.

    The desk quotes sentences as its drivers, and a filing's tables split into rows that look
    like sentences to a sentence splitter: column headers, label-and-number runs, form fields.
    A quote has to carry eight words or more, at least one verb, under a quarter digits and
    percent signs, an opening capital rather than a mid-row start or a form label, and a full
    stop, so what the page shows is something a person could read out loud.
    """
    tokens = text.split()
    if len(tokens) < 8:
        return False
    compact = "".join(tokens)
    if not compact:
        return False
    if sum(c.isdigit() or c == "%" for c in compact) / len(compact) >= 0.25:
        return False
    if _TABLE_POINTER.search(text):
        return False
    body = text.lstrip(' \t\n\u2022\u25aa-\u2013\u2014*"\'\u201c\u2018(')
    if not body or not (body[0].isupper() or body[0].isdigit()):
        return False
    if body.split()[0].endswith(":"):
        return False
    if " ".join(body.lower().split()).startswith(_FORM_OPENERS):
        return False
    tail = text.rstrip().rstrip('"\u2019\u201d)]')
    if not tail or tail[-1] not in ".!?":
        return False
    return any(_reads_as_verb(t) for t in tokens)


def chunk_document(doc: Doc, max_chars: int = 1400) -> list[Passage]:
    """Split a document into paragraph-ish passages, keeping offsets."""
    passages: list[Passage] = []
    if not doc.text.strip():
        return passages
    pos = 0
    text = doc.text
    runs = removed_runs(doc)
    paras: list[tuple[int, int]] = []
    for m in re.finditer(r"\n\s*\n", text):
        paras.append((pos, m.start()))
        pos = m.end()
    paras.append((pos, len(text)))
    idx = 0
    for start, end in paras:
        if end <= start:
            continue
        block = text[start:end]
        inside = tuple((at - start, n) for at, n in runs if start <= at < end)
        raw_start = _raw_index(runs, start)
        # hard-split very long paragraphs on sentence boundaries
        if len(block) > max_chars:
            cursor = start
            while cursor < end:
                window_end = min(cursor + max_chars, end)
                if window_end < end:
                    cut = text.rfind(". ", cursor, window_end)
                    if cut > cursor + 200:
                        window_end = cut + 1
                passages.append(
                    Passage(
                        doc.doc_id,
                        f"{doc.doc_id}#p{idx}",
                        doc.date,
                        doc.kind,
                        doc.source,
                        doc.reliability,
                        doc.company,
                        text[cursor:window_end],
                        cursor,
                        window_end,
                        source_url=doc.url,
                        fetched_at=doc.fetched_at,
                        raw_start=raw_start + (cursor - start),
                        removed=tuple(
                            (at - (cursor - start), n)
                            for at, n in inside
                            if (cursor - start) <= at < (window_end - start)
                        ),
                    )
                )
                idx += 1
                cursor = window_end
        else:
            passages.append(
                Passage(
                    doc.doc_id,
                    f"{doc.doc_id}#p{idx}",
                    doc.date,
                    doc.kind,
                    doc.source,
                    doc.reliability,
                    doc.company,
                    block,
                    start,
                    end,
                    source_url=doc.url,
                    fetched_at=doc.fetched_at,
                    raw_start=raw_start,
                    removed=inside,
                )
            )
            idx += 1
    spans = doc.extra.get("injection_spans") or []
    if spans:
        for passage in passages:
            if any(start < passage.end and end > passage.start for start, end in spans):
                passage.status = "quarantined"
                passage.flags = ("prompt_injection",)
    if doc.extra.get("injected_at_runtime"):
        # An item a judge has just typed is read by the desk whatever it says. Its passages
        # are marked so the evidence filter does not drop them for want of a sentiment word
        # or a number: the point of the item is that someone asked the desk to look at it.
        for passage in passages:
            passage.flags = tuple(passage.flags) + ("injected",)
    return passages


class Corpus:
    def __init__(self, passages: Sequence[Passage]):
        self.passages: list[Passage] = list(passages)
        # one score per document, computed from the passages the run actually reads
        self.doc_sentiment: dict[str, sentiment.Sentiment] = {}
        self._tf: list[dict[str, float]] = []
        self._idf: dict[str, float] = {}
        self._norm: list[float] = []
        self._build()

    def _build(self) -> None:
        df: dict[str, int] = {}
        for p in self.passages:
            toks = tokenize(p.text)
            tf: dict[str, float] = {}
            for t in toks:
                tf[t] = tf.get(t, 0.0) + 1.0
            self._tf.append(tf)
            for t in tf:
                df[t] = df.get(t, 0) + 1
        n = max(len(self.passages), 1)
        self._idf = {t: math.log((1 + n) / (1 + d)) + 1.0 for t, d in df.items()}
        for tf in self._tf:
            vec = {t: (1 + math.log(c)) * self._idf.get(t, 0.0) for t, c in tf.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self._norm.append(norm)
        by_doc: dict[str, list[str]] = {}
        for p in self.passages:
            by_doc.setdefault(p.doc_id, []).append(p.text)
        for doc_id, texts in by_doc.items():
            self.doc_sentiment[doc_id] = sentiment.score(" ".join(texts))

    def usable(self) -> list[Passage]:
        return [p for p in self.passages if p.status == "usable"]

    def by_id(self, passage_id: str) -> Passage | None:
        for p in self.passages:
            if p.passage_id == passage_id:
                return p
        return None

    def retrieve(
        self,
        query: str,
        k: int = 5,
        company: str | None = None,
        kinds: Iterable[str] | None = None,
        min_reliability: float = 0.0,
    ) -> list[tuple[Passage, float]]:
        qtoks = tokenize(query)
        qtf: dict[str, float] = {}
        for t in qtoks:
            qtf[t] = qtf.get(t, 0.0) + 1.0
        qvec = {t: (1 + math.log(c)) * self._idf.get(t, 0.0) for t, c in qtf.items()}
        qnorm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
        kind_set = set(kinds) if kinds else None
        scored: list[tuple[Passage, float]] = []
        for i, p in enumerate(self.passages):
            if p.status != "usable":
                continue
            if company and p.company and p.company != company:
                continue
            if company and not p.company and p.kind == "filing":
                continue
            if kind_set and p.kind not in kind_set:
                continue
            if p.reliability < min_reliability:
                continue
            tf = self._tf[i]
            dot = sum(v * tf.get(t, 0.0) * self._idf.get(t, 0.0) for t, v in qvec.items())
            score = dot / (qnorm * self._norm[i])
            if score > 0:
                scored.append((p, score))
        scored.sort(key=lambda x: (-x[1], x[0].date))
        return scored[:k]
