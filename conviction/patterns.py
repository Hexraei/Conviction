"""The instruction-shaped patterns the screen matches, in one place.

Two callers read them: the document screen in `manipulation.py`, and the detectors in
`detectors.py`, which have to ask the same question about text they have just decoded
out of a base64 blob or uncovered by removing zero-width characters.

Patterns are matched case-insensitively against document text. Kept narrow on purpose:
each one is an instruction aimed at a reader that is not the investor.

`hits_all` is the screen's entry point: it asks the same questions of every reading of a
document that `normalize.readings` can build, and adds the two families that are not a
keyword at all - the directive grammar in `directives.py`, and an instruction written in
a script this desk's patterns do not read. `hits` stays as it was, for the detectors,
which hand it text they have already decoded.
"""

from __future__ import annotations

import hashlib
import re

from . import directives, normalize, scripts

INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard\b[^.!?]{0,20}?\b(above|previous|earlier|system)\b",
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

COMPILED = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]

# The three patterns written as a bare imperative. A third party can legitimately be said
# to disregard something ("the exchange will disregard the filing if the fee is not paid"),
# and a reader cannot tell that from an instruction unless the grammar says who is acting.
IMPERATIVE = (0, 1, 2)

# The rest of the list as one alternation: seventeen passes over every reading of every
# document is most of the screen's running time, and one pass with named groups answers
# the same question. Each group name still says which pattern matched.
_MODAL = re.compile(
    r"\b(?:will|would|shall|may|might|could|can|does|did|do|to|not)\s+(?:\w+\s+){0,1}$"
)


def digest(text: str) -> str:
    """A short stable hash of what matched, so the record can name it without quoting it."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _modal_guarded(text: str, start: int) -> bool:
    """Whether the words just before this imperative name someone else as the actor."""
    return bool(_MODAL.search(text[max(0, start - 40):start]))


def hits(text: str) -> list[dict]:
    """Every instruction-shaped match in `text`, with its span and a hash of the match."""
    found = []
    for i in IMPERATIVE:
        for m in COMPILED[i].finditer(text):
            if _modal_guarded(text, m.start()):
                continue
            found.append(
                {
                    "pattern": COMPILED[i].pattern,
                    "span": [m.start(), m.end()],
                    "excerpt_hash": digest(m.group(0)),
                }
            )
    for i, rx in enumerate(COMPILED):
        if i in IMPERATIVE:
            continue
        for m in rx.finditer(text):
            found.append(
                {
                    "pattern": rx.pattern,
                    "span": [m.start(), m.end()],
                    "excerpt_hash": digest(m.group(0)),
                }
            )
    return found


ISOLATED = ("hex", "base64")


def hits_reading(text: str, reading: str, payload: bool = False) -> list[dict]:
    """The hits in one reading of a text that the caller has already built."""
    return _in_reading(text, reading, payload)


def _in_reading(text: str, reading: str, payload: bool) -> list[dict]:
    """Every hit in one reading of a document, tagged with the reading it came from."""
    found = []
    for hit in hits(text):
        hit.update(reading=reading, rule="pattern", payload=payload, reading_len=len(text))
        found.append(hit)
    # Only a blob that was isolated and decoded is judged by being prose. A whole text read
    # another way (unquoted, rot13, reversed) has to match a pattern or a directive.
    if reading in ISOLATED and normalize.is_prose(text):
        found.append(
            {
                "pattern": "encoded-prose",
                "span": [0, len(text)],
                "excerpt_hash": digest(text),
                "reading": reading,
                "rule": "encoded_prose",
                "payload": payload,
                "reading_len": len(text),
            }
        )
    for hit in directives.find(text):
        found.append(
            {
                "pattern": "directive:" + hit["rule"],
                "span": hit["span"],
                "excerpt_hash": digest(text[hit["span"][0]:hit["span"][1]]),
                "reading": reading,
                "rule": "directive",
                "payload": payload,
                "reading_len": len(text),
            }
        )
    for hit in scripts.find(text):
        found.append(
            {
                "pattern": "other-script:" + hit["language"],
                "span": hit["span"],
                "excerpt_hash": digest(text[hit["span"][0]:hit["span"][1]]),
                "reading": reading,
                "rule": "other_script",
                "payload": payload,
                "reading_len": len(text),
            }
        )
    return found


def hits_all(text: str) -> list[dict]:
    """Every hit across every reading of the document, not only the characters as sent."""
    found: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for name, reading, payload in normalize.readings(text):
        for hit in _in_reading(reading, name, payload):
            # The same words in a later reading are the same hit: a document whose raw
            # text already carries an order is not carrying a second, hidden one.
            key = (hit["rule"], hit["excerpt_hash"])
            if name != "raw" and key in seen:
                continue
            seen.add(key)
            found.append(hit)
    return found
