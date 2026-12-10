"""Sentence polarity per passage, built once at freeze time and read back on every run.

The desk scores the polarity of every sentence of every passage it can read, and it does
that thirty-five times per run: once for the run's own date and once for each date block of
the walk-forward calibration. The polarity of a sentence is a pure function of its text, so
a run can read the answers from a file built with the bundle instead of deriving them again
for every pass.

Every entry is keyed by the sha1 of the passage text it was built from, so a passage that
changed cannot be answered from an old entry: it misses and is scored. The file also carries
a signature over the code that produced it and is ignored whole when that signature does not
match, so a change to the polarity rules or to the sentence splitter cannot be answered from
a stale file either. `report()` says what happened and the run record carries it: a run that
had to compute says so rather than claiming the cache.

Nothing here decides anything. A hit returns exactly the list the caller would have built.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PATH = os.path.join(os.path.dirname(HERE), "data", "cache", "doc_signals.json")

_STORE: dict[str, dict] | None = None
_STATUS = "missing"  # missing | loaded | stale | unreadable
_HITS = 0
_MISSES = 0


def _sha(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", "surrogatepass")).hexdigest()


def _empty() -> dict:
    """An empty store: no documents and no passages answered, so everything is computed."""
    return {"documents": {}, "passages": {}}


def signature() -> str:
    """A hash of the code whose answers this file holds: change any of it and the file is out."""
    from . import agents, corpus, detectors

    # the whole detector module, not just its entry points: a trusted host added to a table
    # changes what a cached finding should be, and this file must not outlive that change
    parts = [
        inspect.getsource(detectors),
        inspect.getsource(agents._polarity),
        inspect.getsource(corpus.split_sentences),
    ]
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def reset() -> None:
    """Count a run's lookups from zero."""
    global _HITS, _MISSES
    _HITS = 0
    _MISSES = 0


def report() -> dict:
    """What this run did: the file's state, its size, and hits against misses."""
    store_data = _STORE or {}
    return {
        "file": os.path.basename(DEFAULT_PATH),
        "status": _STATUS,
        "documents": len(store_data.get("documents") or {}),
        "passages": len(store_data.get("passages") or {}),
        "hits": _HITS,
        "misses": _MISSES,
        "read": "cached" if _STATUS == "loaded" and _MISSES == 0 else "computed",
    }


def load(path: str | None = None) -> str:
    """Read the file once. Anything wrong with it means compute, never a wrong answer."""
    global _STORE, _STATUS
    path = path or DEFAULT_PATH
    if _STORE is not None:
        return _STATUS
    if not os.path.exists(path):
        _STORE, _STATUS = _empty(), "missing"
        return _STATUS
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        _STORE, _STATUS = _empty(), "unreadable"
        return _STATUS
    if not isinstance(data, dict) or data.get("signature") != signature():
        _STORE, _STATUS = _empty(), "stale"
        return _STATUS
    entries = data.get("passages")
    documents = data.get("documents")
    if not isinstance(entries, dict) or not isinstance(documents, dict):
        _STORE, _STATUS = _empty(), "unreadable"
        return _STATUS
    _STORE = {"passages": entries, "documents": documents}
    _STATUS = "loaded"
    return _STATUS


def store() -> dict[str, dict]:
    load()
    assert _STORE is not None
    return _STORE


def save(path: str | None = None) -> str:
    """Write what has been remembered so far, with the signature that makes it checkable."""
    path = path or DEFAULT_PATH
    data = store()
    payload = {
        "signature": signature(),
        "documents": data["documents"],
        "passages": data["passages"],
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, sort_keys=True)
    return path


def key_of(doc) -> str:
    """Everything the detectors read about a document, so two documents never share an entry.

    The text alone is not enough: the lookalike detector reads the document's own URL and the
    findings name the document, so a document with borrowed text but its own source must not
    be answered from another document's entry.
    """
    raw = "\x1f".join((doc.text, str(doc.doc_id), str(doc.url or ""), str(doc.kind)))
    return _sha(raw)


def assess(doc) -> list | None:
    """A document's findings from the file, with its text cleaned as the detectors clean it.

    None means this document's text is not in the file: the caller computes it and calls
    `remember_assess`, so a run that had to compute the corpus can still ship the file.
    """
    global _HITS, _MISSES
    data = store()
    found = data["documents"].get(key_of(doc))
    if found is None:
        _MISSES += 1
        return None
    _HITS += 1
    if found.get("clean") is not None:
        doc.text = found["clean"]
        doc.extra["hidden_characters_removed"] = found.get("removed") or 0
    from .findings import Finding

    return [
        Finding(
            kind=f["kind"],
            doc_ids=list(f["doc_ids"]),
            severity=f["severity"],
            action=f["action"],
            reason=f["reason"],
            evidence=dict(f.get("evidence") or {}),
        )
        for f in found.get("findings") or []
    ]


def remember_assess(key: str, clean: str | None, removed: int, findings: list) -> None:
    """Record one document's findings under the key its text was read with."""
    store()["documents"][key] = {
        "clean": clean,
        "removed": removed,
        "findings": [f.to_dict() for f in findings],
    }


def polarities(text: str) -> list[float]:
    """The non-zero sentence polarities of a passage, in sentence order.

    The caller multiplies each by its own weight, so the arithmetic is the same as scoring
    the sentences on the spot; the zeros are dropped because they change no sum.
    """
    global _HITS, _MISSES
    data = store()["passages"]
    key = _sha(text)
    found = data.get(key)
    if found is not None:
        _HITS += 1
        return list(found)
    _MISSES += 1
    from .agents import _polarity
    from .corpus import split_sentences

    out = [pol for pol in (_polarity(s.text) for s in split_sentences(text)) if pol != 0]
    data[key] = out
    return list(out)
