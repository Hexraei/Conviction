"""The instruction-shaped patterns the screen matches, in one place.

Two callers read them: the document screen in `manipulation.py`, and the detectors in
`detectors.py`, which have to ask the same question about text they have just decoded
out of a base64 blob or uncovered by removing zero-width characters.

Patterns are matched case-insensitively against document text. Kept narrow on purpose:
each one is an instruction aimed at a reader that is not the investor.
"""

from __future__ import annotations

import hashlib
import re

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

COMPILED = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


def digest(text: str) -> str:
    """A short stable hash of what matched, so the record can name it without quoting it."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def hits(text: str) -> list[dict]:
    """Every instruction-shaped match in `text`, with its span and a hash of the match."""
    found = []
    for rx in COMPILED:
        for m in rx.finditer(text):
            found.append(
                {
                    "pattern": rx.pattern,
                    "span": [m.start(), m.end()],
                    "excerpt_hash": digest(m.group(0)),
                }
            )
    return found
