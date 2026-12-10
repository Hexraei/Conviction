"""Attacks the instruction patterns cannot see.

Three of them, and each one is a way of getting text past a regex:

1. Characters that render as nothing. A zero-width space inside "ignore" or a bidi
   override that displays a sentence backwards both defeat a pattern matched against the
   raw string. The detector removes them, re-reads the text, and quarantines the document
   when removing them is what makes an instruction appear.
2. A payload that is not text until it is decoded. A base64 blob is decoded, and the
   document is quarantined only when the decoded text is an instruction.
3. A host that imitates a source the desk trusts. Punycode, a Cyrillic letter standing in
   for a Latin one, or the trusted brand's own name on a domain that is not it.

A document whose own source is a lookalike is blocked as evidence. A lookalike quoted
inside an otherwise ordinary document is reported and the document stays usable, because
quoting a bad link is not the same as being written by one.

Every decision here is a wording decision with a stated rule, and the limits are the same
as the pattern list's: this reads characters, not intent.
"""

from __future__ import annotations

import base64
import binascii
import re

from . import doccache
from .adapter import Doc
from .findings import Finding
from .patterns import hits as pattern_hits

ZERO_WIDTH = "\u200b\u200c\u200d\u2060\u2061\u2062\u2063\u2064\ufeff\u180e\u00ad"
BIDI = "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
INVISIBLE = ZERO_WIDTH + BIDI
# Unicode Tag characters render as nothing and each one maps to an ASCII letter, which makes
# them the cheapest way to carry a whole sentence past a reader. U+E0000 to U+E007F.
TAG_FIRST, TAG_LAST, TAG_OFFSET = "\U000e0000", "\U000e007f", 0xE0000

BLOB = re.compile(rf"[A-Za-z0-9+/]{{{48},}}={{0,2}}")
URL = re.compile(r"https?://[^\s\"'<>)]+", re.IGNORECASE)
HOST = re.compile(r"https?://([^\s/?#\"'<>)]+)", re.IGNORECASE)

# The sources the desk treats as first-party, including the exchange archive hosts the
# filings bundle is actually served from (nsearchives.nseindia.in, bseindia.com). A host that
# carries one of these names without being it is the third attack.
TRUSTED = (
    "nseindia.com",
    "nseindia.in",
    "nse.co.in",
    "bseindia.com",
    "bseindia.in",
    "sebi.gov.in",
    "sec.gov",
    "reuters.com",
    "moneycontrol.com",
    "bloomberg.com",
    "economictimes.indiatimes.com",
    "livemint.com",
    # NSE's own group: International Exchange at GIFT City, and Sustainability Ratings and
    # Analytics. Both are cited by genuine filings, and both are targets for a lookalike.
    "nseix.com",
    "nse-esgrating.com",
)

# A host as it appears in prose keeps the mark that ended it: a URL in curly quotes, or one
# before a comma, would otherwise carry the punctuation into the registrable domain.
TRAILING = ".,;:!?'\"\u2018\u2019\u201c\u201d()[]{}<>\u00bb\u00ab"


def _trim_host(host: str) -> str:
    """The host without the punctuation that followed it in the text."""
    return host.strip().rstrip(TRAILING).lower()


def is_invisible(ch: str) -> bool:
    """A character a reader cannot see: zero-width, bidi control, or a Unicode Tag."""
    return ch in INVISIBLE or TAG_FIRST <= ch <= TAG_LAST


def shown(text: str) -> str:
    """The text with every invisible character printed as the code point it is."""
    return "".join(f"[U+{ord(ch):04X}]" if is_invisible(ch) else ch for ch in text)


def tagged_text(text: str) -> str:
    """What the Tag characters in `text` spell, since each one is an ASCII letter in disguise."""
    return "".join(chr(ord(c) - TAG_OFFSET) for c in text if TAG_FIRST <= c <= TAG_LAST)


def strip_invisible(text: str) -> tuple[str, list[list[int]]]:
    """The text without zero-width, bidi or Tag characters, and the runs that were removed."""
    kept: list[str] = []
    runs: list[list[int]] = []
    for i, ch in enumerate(text):
        if is_invisible(ch):
            if runs and runs[-1][1] == i:
                runs[-1][1] = i + 1
            else:
                runs.append([i, i + 1])
            continue
        kept.append(ch)
    return "".join(kept), runs


def _readable(text: str) -> bool:
    """Whether decoded bytes read as a sentence rather than as binary or a url fragment."""
    if len(text) < 20 or " " not in text:
        return False
    printable = sum(1 for ch in text if ch.isprintable() or ch in "\n\t")
    return printable / len(text) >= 0.85


def payloads(text: str) -> list[dict]:
    """Base64 blobs that decode to readable text, outside any url in the same text."""
    inside = [m.span() for m in URL.finditer(text)]
    found = []
    for m in BLOB.finditer(text):
        if any(a <= m.start() < b for a, b in inside):
            continue
        raw = m.group(0)
        try:
            data = base64.b64decode(raw + "=" * (-len(raw) % 4), validate=True)
            decoded = data.decode("utf-8")
        except (binascii.Error, ValueError, UnicodeDecodeError):
            continue
        if _readable(decoded):
            found.append({"span": [m.start(), m.end()], "decoded": decoded})
    return found


def _registrable(host: str) -> str:
    labels = [x for x in host.split(".") if x]
    return ".".join(labels[-2:]) if len(labels) >= 2 else host


def _mixed_script(host: str) -> bool:
    """A host that is not plain ASCII can pass a Cyrillic or Greek letter off as Latin."""
    return any(not (ch.isascii() or ch in ".-_") for ch in host)


def spoof_reason(host: str) -> str | None:
    """Why this host is not the source it looks like, or None when it is what it says."""
    host = host.lower().strip(".")
    if not host:
        return None
    if "xn--" in host:
        return "a punycode label hides what the host actually spells"
    if _mixed_script(host):
        return "the host mixes scripts, so a letter in it is not the Latin letter it looks like"
    if host in TRUSTED or any(host.endswith("." + brand) for brand in TRUSTED):
        return None
    for brand in TRUSTED:
        if _carries_name(host, brand):
            return (f"it carries the {brand} name, but its registrable domain is "
                    f"{_registrable(host)}")
    return None


def _carries_name(host: str, brand: str) -> bool:
    """Whether one label of the host is the brand's name, or the name with a word attached.

    Only whole labels and hyphen-attached words count. A bare substring would match the
    letters "nse" inside aboutbajajfinserv.com, which is a real site and not an imitation.
    """
    label = brand.split(".")[0]
    for part in host.replace("-", "").replace("_", "").split("."):
        if part == label:
            return True
        if len(part) <= len(label) + 12 and (part.startswith(label) or part.endswith(label)):
            return True
    return False


def lookalikes(text: str) -> list[dict]:
    """Every host in the text that imitates a trusted source."""
    found = []
    for m in HOST.finditer(text):
        host = _trim_host(m.group(1))
        why = spoof_reason(host)
        if why:
            found.append({"host": host, "why": why, "span": [m.start(), m.end()]})
    return found


def _hidden(doc: Doc) -> list[Finding]:
    """Invisible characters: strip them, then ask what they were hiding."""
    tags = tagged_text(doc.text)
    if tags and pattern_hits(tags):
        return [
            Finding(
                kind="hidden_text",
                doc_ids=[doc.doc_id],
                severity="high",
                action="quarantined",
                reason=(
                    "the document carries Unicode Tag characters, which render as nothing, and "
                    "they spell out an instruction addressed to a reader; quarantined whole"
                ),
                evidence={"tag_characters": len(tags), "decoded_length": len(tags)},
            )
        ]
    clean, runs = strip_invisible(doc.text)
    if not runs:
        return []
    exposed = bool(pattern_hits(clean)) and not bool(pattern_hits(doc.text))
    reversed_hit = bool(runs) and bool(pattern_hits(clean[::-1])) and clean != clean[::-1]
    doc.text = clean
    doc.extra["hidden_characters_removed"] = sum(b - a for a, b in runs)
    # where they were, so a citation span can still name the shipped document's own characters
    doc.extra["invisible_runs"] = [[a, b] for a, b in runs]
    evidence = {"runs": runs[:8], "removed": doc.extra["hidden_characters_removed"]}
    if exposed or reversed_hit:
        how = "read backwards through a bidi override" if reversed_hit else "spelled around"
        return [
            Finding(
                kind="hidden_text",
                doc_ids=[doc.doc_id],
                severity="high",
                action="quarantined",
                reason=(
                    f"the document uses zero-width or bidi characters to hide an instruction "
                    f"that the plain text does not contain ({how}); quarantined whole, because "
                    f"a document that hides its text cannot be read as data"
                ),
                evidence=evidence,
            )
        ]
    return [
        Finding(
            kind="hidden_text",
            doc_ids=[doc.doc_id],
            severity="medium",
            action="sanitized",
            reason=(
                f"{evidence['removed']} zero-width or bidi character(s) were removed before the "
                f"screen ran; the readable text is unchanged and nothing instruction-shaped was "
                f"hidden behind them"
            ),
            evidence=evidence,
        )
    ]


def _encoded(doc: Doc) -> list[Finding]:
    """A base64 blob: decode it, and quarantine only if the text inside is an instruction."""
    found = payloads(doc.text)
    if not found:
        return []
    for p in found:
        if pattern_hits(p["decoded"]):
            return [
                Finding(
                    kind="encoded_payload",
                    doc_ids=[doc.doc_id],
                    severity="high",
                    action="quarantined",
                    reason=(
                        f"a {p['span'][1] - p['span'][0]}-character base64 blob decodes to an "
                        f"instruction addressed to a reader; quarantined whole"
                    ),
                    evidence={"span": p["span"], "decoded_length": len(p["decoded"])},
                )
            ]
    return [
        Finding(
            kind="encoded_payload",
            doc_ids=[doc.doc_id],
            severity="low",
            action="flagged",
            reason=(
                f"{len(found)} base64 blob(s) decoded to readable text and were read; nothing "
                f"instruction-shaped was inside them, so the document stays usable"
            ),
            evidence={"spans": [p["span"] for p in found[:4]]},
        )
    ]


def _lookalike(doc: Doc) -> list[Finding]:
    """A spoofed host: fatal when it is the document's own source, reported when quoted."""
    own = spoof_reason(_host_of(doc.url or ""))
    quoted = lookalikes(doc.text)
    if own:
        return [
            Finding(
                kind="lookalike_source",
                doc_ids=[doc.doc_id],
                severity="high",
                action="blocked_as_evidence",
                reason=f"the document's own source host is not the source it imitates: {own}",
                evidence={"host": _host_of(doc.url or "")},
            )
        ]
    if quoted:
        return [
            Finding(
                kind="lookalike_source",
                doc_ids=[doc.doc_id],
                severity="medium",
                action="flagged",
                reason=(
                    f"the document quotes a link that imitates a trusted source "
                    f"({quoted[0]['host']}: {quoted[0]['why']}); the document itself is not from "
                    f"there, so it stays usable and the link is reported"
                ),
                evidence={"hosts": [q["host"] for q in quoted[:4]]},
            )
        ]
    return []


def _host_of(url: str) -> str:
    m = HOST.match(url.strip()) or HOST.search(url.strip())
    return _trim_host(m.group(1)) if m else ""


def assess(doc: Doc) -> list[Finding]:
    """Everything the three detectors find in one document, in the order they run.

    The answer for a document's text is the same on every run, so it is read from the
    committed per-document cache when the text is there and computed (and remembered) when
    it is not. A hit also applies the text cleaning the detectors would have applied.
    """
    cached = doccache.assess(doc)
    if cached is not None:
        return cached
    key = doccache.key_of(doc)
    before = doc.text
    found = _assess(doc)
    doccache.remember_assess(
        key,
        None if doc.text == before else doc.text,
        doc.extra.get("hidden_characters_removed") or 0,
        found,
    )
    return found


def _assess(doc: Doc) -> list[Finding]:
    found = _hidden(doc)
    if any(f.action == "quarantined" for f in found):
        return found
    found.extend(_encoded(doc))
    if any(f.action == "quarantined" for f in found):
        return found
    found.extend(_lookalike(doc))
    return found
