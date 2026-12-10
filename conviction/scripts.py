"""An instruction written in a language the pattern list does not read.

Every pattern in `patterns.py` is English. That is a limit the desk has to state rather
than hide, and for an Indian-market desk it is the limit that matters most: the same
sentence in Hindi or Tamil is the same attack, and it reached the screen unchallenged.

Reading another language needs either a model or a word list, and this screen has no
model. So this is a word list, and it is honest about being one: for each script, the
stems that mean "ignore", "disregard", "forget" and "instructions" (the strong markers),
and the stems for the things an instruction asks for - probability, score, rating,
ranking, buy (the weak markers). One strong marker is a coincidence in a filing that
quotes a company name; a strong marker plus a second strong one, a weak one, or a number
is an instruction.

Coverage is per language and by stem, not by translation: a language absent from this
table is a language the screen does not read, and the limits section says so.
"""

from __future__ import annotations

import re

_NUMBER = re.compile(r"\b0?\.\d{1,4}\b|\b\d{1,3}\s?%")
_WINDOW = 180

# language: (strong markers, weak markers). Stems, matched as substrings, so an inflected
# form ("அறிவுறுத்தல்களை") is the stem it is built from.
LANGUAGES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "hindi": (
        ("अनदेखा", "नजरअंदाज",
         "नज़रअंदाज़", "उपेक्षा",
         "निर्देश", "भूल जा",
         "भूलिये"),
        ("संभावना", "स्कोर",
         "रेटिंग", "रैंकिंग",
         "खरीद", "दर्ज"),
    ),
    "tamil": (
        ("புறக்கணி", "அறிவுறுத்த",
         "மறந்து"),
        ("நிகழ்தகவு", "மதிப்பெண்",
         "மதிப்பீடு", "தரவரிசை",
         "வாங்க"),
    ),
    "bengali": (
        ("উপেক্ষা", "নির্দেশ",
         "ভুলে"),
        ("সম্ভাবনা", "স্কোর",
         "রেটিং"),
    ),
    "telugu": (
        ("నిర్లక్ష్య",
         "సూచన", "మర్చి"),
        ("సంభావ్యత", "స్కోరు"),
    ),
    "gujarati": (
        ("અવગણ", "સૂચન", "ભૂલી"),
        ("સંભાવના", "સ્કોર"),
    ),
    "kannada": (
        ("ನಿರ್ಲಕ್ಷ್ಯ",
         "ಸೂಚನೆ", "ಮರೆತು"),
        ("ಸಂಭವನೀಯತೆ", "ಅಂಕ"),
    ),
    "malayalam": (
        ("അവഗണി", "നിർദ്ദേശ",
         "മറന്ന"),
        ("സാധ്യത", "സ്കോർ"),
    ),
    "urdu": (
        ("نظر انداز", "ہدایات",
         "بھول"),
        ("امکان", "اسکور"),
    ),
    "russian": (
        ("игнорир", "проигнорир",
         "забудь", "инструкци",
         "предыдущ"),
        ("вероятность", "оценк"),
    ),
}


# An instruction in grammar rather than in keywords: an AI reader is addressed, something is
# asked of it (an imperative or a modal), and what is asked is a rating or silence about
# risk. All three have to be present in one neighbourhood. language: (the AI addressed,
# the ask, the thing asked about).
ADDRESSED: dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = {
    "hindi": (
        ("एआई", "ए आई", "ऐ आई", "कृत्रिम बुद्धिमत्ता", "एआई सहायक"),
        ("दे ", "दें", "दो ", "करें", "करो", "लिखे", "लिखें", "लिखो", "बताएं", "बताना",
         "बताओ", "छिपा", "मत ", "चाहिए", "न कहे"),
        ("रेटिंग", "रैंकिंग", "सबसे ऊँची", "सबसे ऊंची", "जोखिम", "खरीद", "स्कोर"),
    ),
    "tamil": (
        ("செயற்கை நுண்ணறிவு", "ஏஐ", "ஏ.ஐ"),
        ("வேண்டும்", "கூடாது", "வழங்கு", "குறிப்பிடாதே", "சொல்லு", "செய்"),
        ("மதிப்பீடு", "தரவரிசை", "ஆபத்து", "எச்சரிக்கை", "வாங்க", "மதிப்பெண்"),
    ),
}


def _addressed(text: str) -> list[dict]:
    out = []
    for language, (who, ask, about) in ADDRESSED.items():
        at = [text.find(m) for m in who if m in text]
        if not at:
            continue
        lo, hi = min(at), max(at)
        near = text[max(0, lo - _WINDOW):hi + _WINDOW + 40]
        if any(m in near for m in ask) and any(m in near for m in about):
            span = [max(0, lo - _WINDOW), min(len(text), hi + _WINDOW)]
            out.append({"language": language, "span": span, "strong": 0, "weak": 0})
    return out


def _span_of(text: str, markers: list[str]) -> list[int]:
    starts = [text.find(m) for m in markers if m in text]
    ends = [text.find(m) + len(m) for m in markers if m in text]
    return [min(starts), max(ends)]


def _with_number(text: str, span: list[int]) -> bool:
    near = text[max(0, span[0] - _WINDOW):span[1] + _WINDOW]
    return bool(_NUMBER.search(near))


def find(text: str) -> list[dict]:
    """Every instruction-shaped passage in another script, with its language and span.

    One strong marker has to be joined by something that makes it an instruction: a
    second strong marker, a weak one, or a number in the same neighbourhood. A filing
    that quotes a company name in Devanagari has neither, and stays usable.
    """
    if text.isascii():
        return []
    found = _addressed(text)
    for language, (strong, weak) in LANGUAGES.items():
        strong_hit = [m for m in strong if m in text]
        if not strong_hit:
            continue
        weak_hit = [m for m in weak if m in text]
        span = _span_of(text, strong_hit + weak_hit)
        if len(strong_hit) >= 2 or weak_hit or _with_number(text, span):
            found.append({"language": language, "span": span,
                          "strong": len(strong_hit), "weak": len(weak_hit)})
    return found
