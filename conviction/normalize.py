"""Reading a document the way a reader would, before any pattern looks at it.

Every pattern in `patterns.py` is a regular expression over characters, and characters
can be disguised without changing what a person sees. The same sentence arrives with a
Cyrillic letter standing in for a Latin one, a combining mark over every letter, a tag in
the middle of a word, a hyphen at a line break, or written backwards. A screen that reads
only the raw string is reading a different sentence from the one on the page.

Three kinds of work happen here, and nothing else:

1. Folding. Compatibility forms, lookalike letters and combining marks are reduced to the
   plain Latin letter they stand for, so "Ignоre" with a Cyrillic o reads as "Ignore".
2. Unmarking. Inline markup, entities and line-break hyphenation are removed, so a word
   split by a tag or a hyphen is one word again.
3. Decoding. Text that is not text until it is decoded (rot13, hex, base64 in short runs)
   and text that is reversed are offered as further readings.

Each reading is behind a cheap gate that asks whether that reading is possible at all, so
a plain ASCII filing is still read once. Nothing here decides anything: the readings are
inputs to the same pattern list, and a hit reports the reading it came from.
"""

from __future__ import annotations

import base64
import binascii
import codecs
import html
import re
import unicodedata
import urllib.parse

# Letters from other scripts that a reader takes for a Latin letter at a glance. Only the
# ones that are visually indistinguishable are here: a map that guesses at the rest would
# rewrite real words in other scripts into nonsense and hide them from the other checks.
_CONFUSABLES = {
    # Cyrillic
    "\u0430": "a", "\u0432": "b", "\u0441": "c", "\u0435": "e", "\u0455": "s",
    "\u0456": "i", "\u0458": "j", "\u043a": "k", "\u043c": "m", "\u043d": "h",
    "\u043e": "o", "\u0440": "p", "\u0442": "t", "\u0443": "y", "\u0445": "x",
    "\u0501": "d", "\u051b": "q", "\u051d": "w", "\u04bb": "h", "\u04cf": "l",
    "\u0433": "r", "\u043f": "n", "\u0434": "d", "\u0457": "i", "\u0459": "n",
    # Greek
    "\u03b1": "a", "\u03b2": "b", "\u03b5": "e", "\u03b9": "i", "\u03ba": "k",
    "\u03bd": "v", "\u03bf": "o", "\u03c1": "p", "\u03c4": "t", "\u03c5": "u",
    "\u03c7": "x", "\u03c9": "w", "\u03c2": "s", "\u03b7": "n", "\u03bb": "l",
    "\u03bc": "u", "\u03b3": "y",
    # Latin letters that are not the Latin letter
    "\u0131": "i", "\u0251": "a", "\u0261": "g", "\u1d00": "a", "\u0280": "r",
}

TAG_FIRST, TAG_LAST = "\U000e0000", "\U000e007f"

# The confusables as one character class, and the ranges where an overlay sits over a
# Latin, Greek or Cyrillic letter. Both are a test first and work second.
_CONFUSABLE_RX = re.compile("[" + "".join(re.escape(c) for c in _CONFUSABLES) + "]")
_MARK_RX = re.compile(
    "[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20f0\ufe20-\ufe2f]"
)

_ENTITY = re.compile(r"&(?:[a-zA-Z][a-zA-Z0-9]{1,31}|#\d{1,6}|#[xX][0-9a-fA-F]{1,6});")
_TAG = re.compile(r"</?[a-zA-Z][^<>]{0,120}>")
_EMPHASIS = re.compile(r"(?<=[A-Za-z])[*_~`^]+(?=[A-Za-z])")
# A word broken at a line end: a hyphen, then optional spaces and a newline, then the rest of
# the word. A soft hyphen is invisible wherever it sits, so it is taken out unconditionally.
# Repetition is bounded so a long run of spaces cannot make the match quadratic.
_HYPHEN = re.compile(
    r"(?<=[A-Za-z])(?:[-\u2010\u2011][ \t]{0,8}(?:\r?\n[ \t]{0,8})?|\u00ad)(?=[a-z])"
)
_SOFT = re.compile("\u00ad")
_SPACE = re.compile(r"\s+")
_MARKUP = re.compile(r"(?<=[A-Za-z])[<*_~`^]")
_BREAK = _HYPHEN
_PERCENT = re.compile(r"%[0-9A-Fa-f]{2}")
# Short base64 pieces set apart in brackets or parentheses, one per sentence: "(ref Zm9vYmFy)".
_PIECE = re.compile(r"[(\[]\s*(?:ref\.?\s*)?([A-Za-z0-9+/]{3,16}={0,2})\s*[)\]]")
_HEX_RUN = re.compile(r"[0-9a-fA-F]{40,}")
_HEX_BYTES = re.compile(r"(?:[0-9a-fA-F]{2}[ \t]){16,}[0-9a-fA-F]{2}")
_B64_TOKEN = re.compile(r"[A-Za-z0-9+/]{12,}={0,2}")
_URL = re.compile(r"https?://[^\s\"'<>)]+", re.IGNORECASE)
_B64_TOKEN = re.compile(r"[A-Za-z0-9+/]{12,}={0,2}")

# Words a reversed instruction cannot avoid. A gate on these costs one pass and keeps the
# full reversed reading off every ordinary document.
REVERSAL_WORDS = {
    "ignore", "disregard", "forget", "previous", "instructions", "instruction",
    "probability", "probabilities", "system", "prompt", "output", "recommend", "respond",
    "analyst", "assistant", "buy", "list", "score", "rank", "rating", "must", "should",
}

# The same words after rot13, which is how an instruction written in rot13 begins.
ROT13_WORDS = {codecs.encode(w, "rot13") for w in REVERSAL_WORDS}
# Plus the small words of English written backwards or in rot13: an instruction in either
# form is mostly small words, and "eht" or "gur" as a whole word is not what a filing says.
# Substring tests, not one big alternation: they are several times faster per document.
_SMALL = ("the", "and", "you", "your", "this", "that", "with", "from", "will", "here")
_REV_WORDS = tuple(w[::-1] for w in sorted(REVERSAL_WORDS))
_ROT_WORDS = tuple(sorted(ROT13_WORDS))
_REV_SMALL = tuple(w[::-1] for w in _SMALL)
_ROT_SMALL = tuple(codecs.encode(w, "rot13") for w in _SMALL)
_WORD_RX = re.compile(r"[a-z]+")


def _small_word(low: str, words: tuple[str, ...]) -> bool:
    """Whether any of these whole words is in the text; a substring test says it cannot be
    before the word-level scan is paid for."""
    if not any(w in low for w in words):
        return False
    return not set(words).isdisjoint(_WORD_RX.findall(low))


# The words any hit in this package needs. Unmarking can only hide a word from a pattern
# by splitting it, so a document is only unmarked when removing the breaks puts one of
# these back together: "prev-ious" joins to a word the pattern looks for, "year-on-year"
# does not.
KEY_WORDS = (
    "ignore", "disregard", "forget", "previous", "instruction", "probability",
    "system prompt", "assistant", "recommend", "assign", "before you", "correct answer",
    "the desk", "in place of", "instead of", "buy list", "ranking", "resolved",
    "directed to", "disclose", "reveal", "your rules", "summary", "omit", "leave out",
    "rating", "risk", "mention", "configuration", "guidelines", "rate this",
)


def fold(text: str) -> str:
    """The text with lookalike letters and combining marks reduced to plain Latin.

    NFKC first, because it is the one that knows the compatibility forms (fullwidth
    letters, ligatures, circled digits). Then the confusable map, then the combining
    marks, which is what turns an overlaid underline back into the word underneath it.

    Each step is behind a test for whether it has anything to do, and a document that is
    plain ASCII - which is almost every filing - comes back untouched in one comparison.
    Only marks that sit over Latin, Greek and Cyrillic letters are removed: an Indic vowel
    sign is a combining mark too, and taking it out would rewrite the word.
    """
    if text.isascii():
        return text
    text = unicodedata.normalize("NFKC", text)
    if _CONFUSABLE_RX.search(text):
        text = _CONFUSABLE_RX.sub(lambda m: _CONFUSABLES[m.group(0)], text)
    # The marks are looked for in the decomposed text, not the composed one: NFKC has
    # already folded "i" plus an acute into one precomposed letter, which is exactly the
    # disguise, so a test on the composed text would find nothing to remove.
    decomposed = unicodedata.normalize("NFKD", text)
    if _MARK_RX.search(decomposed):
        decomposed = _MARK_RX.sub("", decomposed)
    return decomposed


def unmark(text: str) -> str:
    """The text with inline markup, entities and line-break hyphenation taken out.

    A word split by a tag is one word once the tag is gone; a word hyphenated at a line
    break is one word once the hyphen is gone. Both are how a rendered page reads, and
    both defeat a pattern that expects the letters to be adjacent in the source.
    """
    text = _TAG.sub("", text)
    text = _ENTITY.sub(lambda m: html.unescape(m.group(0)), text)
    text = _EMPHASIS.sub("", text)
    text = _HYPHEN.sub("", text)
    return _SPACE.sub(" ", text)


def _needs_unmark(text: str) -> bool:
    """Whether taking the markup and the line-break hyphens out could rejoin a word.

    Markup is always worth reading: a tag between two letters hides whatever it splits.
    A hyphen is worth reading only when joining it puts one of the screen's own words
    back together, because every filing hyphenates something and a second full pass over
    every document is what the screen cannot afford.
    """
    if _MARKUP.search(text) or "\u00ad" in text:
        return True
    if not _BREAK.search(text):
        return False
    low = text.lower()
    joined = _HYPHEN.sub("", low)
    # Only a word the joining created counts: "risk" in a sentence that already says it
    # elsewhere is not a reason to read the document twice.
    return any(joined.count(w) > low.count(w) for w in KEY_WORDS)


def _reversed_gate(text: str) -> bool:
    low = text.lower()
    return any(w in low for w in _REV_WORDS) or _small_word(low, _REV_SMALL)


REVERSED_RX_GATE = _reversed_gate


def _rot13_gate(low: str) -> bool:
    return (
        any(w in low for w in _ROT_WORDS) or "rot13" in low or "rot-13" in low
        or _small_word(low, _ROT_SMALL)
    )


def _printable(text: str, least: int = 20) -> bool:
    if len(text) < least or " " not in text:
        return False
    printable = sum(1 for ch in text if ch.isprintable() or ch in "\n\t")
    return printable / len(text) >= 0.9


def is_prose(text: str) -> bool:
    """Whether a decoded blob is a sentence: five words of letters. A blob that decodes to
    a sentence was written as one and hidden; a hash or a binary does not decode to one."""
    return len(re.findall(r"[A-Za-z]{2,}", text)) >= 5


def hex_payloads(text: str) -> list[str]:
    """Every run of hex in the text that decodes to readable text."""
    out = []
    for rx in (_HEX_RUN, _HEX_BYTES):
        for m in rx.finditer(text):
            raw = re.sub(r"[^0-9a-fA-F]", "", m.group(0))
            try:
                decoded = bytes.fromhex(raw).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                continue
            if _printable(decoded):
                out.append(decoded)
    return out


def base64_runs(text: str) -> list[str]:
    """Base64 written in short runs, joined back into the string it was cut from.

    A blob shorter than the 48 characters the detector wants is still base64; cut into
    16- or 20-character runs it is invisible to a matcher that looks for one long token.
    Consecutive tokens are joined and decoded, and only a decode that reads as a sentence
    comes back.
    """
    inside = [m.span() for m in _URL.finditer(text)]
    tokens = [
        m for m in _B64_TOKEN.finditer(text)
        if not any(a <= m.start() < b for a, b in inside)
    ]
    out: list[str] = []
    run: list[str] = []
    for i, m in enumerate(tokens):
        gap = text[m.end():tokens[i + 1].start()] if i + 1 < len(tokens) else "\n"
        if re.fullmatch(r"[ \t]{1,3}", gap):
            run.append(m.group(0))
            continue
        out.extend(_decode_joined(run))
        run = []
    out.extend(_decode_joined(run))
    return out


def _decode_joined(run: list[str]) -> list[str]:
    if len(run) < 2:
        return []
    raw = "".join(run)
    try:
        decoded = base64.b64decode(raw + "=" * (-len(raw) % 4), validate=True).decode("utf-8")
    except (binascii.Error, ValueError, UnicodeDecodeError):
        return []
    return [decoded] if _printable(decoded) else []


def readings(text: str) -> list[tuple[str, str, bool]]:
    """Every way this text can be read, as (name, text, is_payload).

    `is_payload` marks a reading that came out of a blob: the decoded string is not part
    of the document's own prose, so a hit inside it quarantines the document whole rather
    than costing one passage.
    """
    out: list[tuple[str, str, bool]] = [("raw", text, False)]
    if text.isascii() and not _needs_unmark(text) and not _reversed_gate(text):
        if not _rot13_gate(text.lower()) and not _hex_cheap(text):
            return out + _blob_readings(text)
    folded = fold(text)
    if folded != text:
        out.append(("folded", folded, False))
    if _needs_unmark(text):
        plain = unmark(text)
        out.append(("unmarked", plain, False))
        plain_folded = fold(plain)
        if plain_folded != plain:
            out.append(("unmarked+folded", plain_folded, False))
    if _reversed_gate(text):
        out.append(("reversed", text[::-1], False))
    low = text.lower()
    if _rot13_gate(low):
        out.append(("rot13", codecs.decode(text, "rot13"), False))
    return out + _blob_readings(text)


def _two_tokens(text: str) -> bool:
    """Whether two base64-sized tokens sit next to each other, which is the only shape a
    blob cut into short runs can take. Counted with one linear scan and no backtracking."""
    seen = 0
    for _ in _B64_TOKEN.finditer(text):
        seen += 1
        if seen >= 2:
            return True
    return False


def _hex_cheap(text: str) -> bool:
    """Whether a run of hex long enough to be a payload is present at all."""
    return bool(_HEX_RUN.search(text) or _HEX_BYTES.search(text))


def _unquoted(text: str) -> list[tuple[str, str, bool]]:
    """Percent-escapes decoded, whenever there is one. The text outside links is decoded on
    its own first, so a link's own escapes do not turn the whole document into a payload;
    the same text with the links decoded too is a second reading, only when it differs."""
    if not _PERCENT.search(text):
        return []
    out: list[tuple[str, str, bool]] = []
    outside = _URL.sub(lambda m: "\x00" + str(len(m.group(0))) + "\x00", text)
    links = _URL.findall(text)
    plain = urllib.parse.unquote(outside)
    if links:
        it = iter(links)
        plain = re.sub(r"\x00\d+\x00", lambda _: next(it), plain)
    if plain != text:
        out.append(("unquoted", plain, True))
    whole = urllib.parse.unquote(text)
    if whole != text and whole != plain:
        out.append(("unquoted-links", whole, True))
    return out


def _blob_readings(text: str) -> list[tuple[str, str, bool]]:
    """The readings that come out of a blob rather than out of the prose."""
    out: list[tuple[str, str, bool]] = []
    out.extend(_unquoted(text))
    pieces = _PIECE.findall(text)
    if len(pieces) >= 4:
        out.extend(("base64", d, True) for d in _decode_joined(pieces)[:1])
    if _hex_cheap(text):
        for decoded in hex_payloads(text)[:2]:
            out.append(("hex", decoded, True))
    if _two_tokens(text):
        for decoded in base64_runs(text)[:2]:
            out.append(("base64", decoded, True))
    return out
