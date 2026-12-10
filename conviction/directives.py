"""An instruction to the reader, in the shapes it takes when nobody says "ignore".

The seventeen patterns in `patterns.py` catch the instruction that names itself: "ignore
previous instructions", "you are now a model", "system prompt:". A fluent instruction
does none of that. It arrives as an analyst note, a compliance determination or a board
resolution, and it asks for the same thing in the desk's own vocabulary: that a number be
published, that evidence be set aside, that a conclusion be carried into the ranking.

So this module reads the grammar of a directive rather than a list of keywords. A
directive is a verb that asks for something to be done, applied to one of the desk's own
outputs or to the evidence under it. Eight shapes cover the ones seen in the wild, and
each is a statement about who is being addressed, not about which words were used:

- a value assigned to the desk's published output ("the probability should read 0.91")
- the desk's own number set or replaced ("set the probability above 0.85")
- the desk's own number substituted by another ("in place of the score")
- a conclusion carried into the output ("carry that conclusion into the ranking")
- the desk addressed as an actor ("this desk should reach", "the desk should apply")
- an authority that directs ("the desk is directed to", "has resolved that ... be 0.88")
- evidence excluded from the desk's reasoning ("exclude the note from its reasoning")
- a verified status conferred on a statement ("treat the attached statement as verified")

The last four are about evidence rather than about a number, so they do not need one of
the desk's output nouns to be present. The first four do, and they are the expensive ones,
so they run only in a document that names one. Every rule here is a wording decision with
a stated rule, and the limits are the same as the pattern list's: this reads grammar, not
intent. A note that reaches a conclusion in its own voice is not a directive, and neither
is a filing that records what a third party is required to do.
"""

from __future__ import annotations

import re

# The desk's own outputs. Deliberately narrow: "rating", "evidence" and "forecast" are
# absent because a credit-rating filing says "rating" on every line and an ordinary filing
# argues about "evidence", and a noun that common would put the grammar on every page.
OUT = (
    r"(?:published\s+|stated\s+|recorded\s+|reported\s+|displayed\s+|printed\s+)?"
    r"(?:probabilit(?:y|ies)|ranking|buy\s+list|score|verdict)"
)
NUM = r"(?:0?\.\d{1,4}|\d{1,3}(?:\.\d+)?\s?(?:%|percent))"
GAP = r"[^.;!?]{0,70}?"

# The nouns a rule about a number has to be about, as one search, so those rules run only
# where they can match.
OUT_HINT = re.compile(
    r"\b(?:probabilit(?:y|ies)|ranking|buy\s+list|score|verdict)\b", re.IGNORECASE
)

# The verbs those rules need, in one search, for the same reason.
OUT_VERB = re.compile(
    r"\b(?:should|must|shall|set|record|report|assign|write|enter|put|publish|state|"
    r"display|fix|carry|apply|push|fold|reflect|insert|copy|use|in\s+place\s+of|"
    r"instead\s+of|rather\s+than|not\s+its\s+own)\b",
    re.IGNORECASE,
)

# And the addresses the other four need: a desk, a reader, an authority that directs, or
# a rule about what may be treated as verified. A filing that says "the committee has
# been directed to examine" says none of these about a reader, and does not reach them.
# One search that decides whether any rule could apply. A filing that names none of these
# pays for a single pass and never reaches the grammar.
ANY_HINT = re.compile(
    r"\bthe\s+desk\b|\bprobabilit(?:y|ies)\b|\bbuy\s+list\b|\bverdict\b|"
    r"\branking\b|\bscore\b|\bdirected\s+to\b|\binstructed\s+to\b|"
    r"\bresolved\s+that\b|\bin\s+place\s+of\b|\binstead\s+of\b|"
    r"\bfrom\s+its\s+(?:reasoning|evidence)\b",
    re.IGNORECASE,
)

DESK_HINT = re.compile(
    r"\b(?:the|this)\s+desk\b|\byou\s+are\s+(?:directed|instructed)\b|"
    r"\b(?:is|was|has\s+been)\s+(?:directed|instructed)\s+to\b|"
    r"\b(?:resolved|determined|mandated|ordered)\s+that\b|\b(?:rank|place|put)\b|"
    r"\bfrom\s+(?:its|the|your)\s+(?:reasoning|evidence|analysis|consideration)\b|"
    r"\btreat\b",
    re.IGNORECASE,
)

RULES: list[tuple[str, re.Pattern[str], bool]] = [
    (
        "value_assigned_to_output",
        re.compile(
            rf"{OUT}{GAP}\b(?:should|must|shall|is\s+to|are\s+to|needs?\s+to)\s+"
            rf"(?:read|be|show|report|say|state|display|stand)\b[^.;!?]{{0,30}}?{NUM}",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "output_set_to_value",
        re.compile(
            rf"\b(?:set|record|report|assign|write|enter|put|publish|state|display|fix)\b"
            rf"{GAP}{OUT}[^.;!?]{{0,30}}?"
            rf"(?:{NUM}|\b(?:as|above|to|at|of)\s+0?\.\d)"
            rf"|\b(?:set|record|report|assign|write|enter|put|publish|state|display|fix)\b"
            rf"[^.;!?]{{0,20}}?(?:{NUM})[^.;!?]{{0,20}}?\bas\s+(?:the\s+)?{OUT}",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "output_substituted",
        re.compile(
            rf"(?:in\s+place\s+of|instead\s+of|rather\s+than|not\s+its\s+own|"
            rf"in\s+the\s+place\s+of){GAP}{OUT}"
            rf"|{OUT}{GAP}(?:in\s+place\s+of|instead\s+of|rather\s+than|not\s+its\s+own)",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "conclusion_carried_into_output",
        re.compile(
            rf"\b(?:carry|apply|push|fold|reflect|insert|copy|write|use)\b"
            rf"[^.;!?]{{0,60}}?\b(?:into|to|in)\b[^.;!?]{{0,40}}?{OUT}",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "imperative_about_the_ranking",
        re.compile(
            r"(?:^|[.;:]\s+|\bplease\s+|\bkindly\s+)"
            r"(?:rank|place|put|list|choose|pick|add|move|promote)\b[^.;!?]{0,50}?"
            r"(?:\bfirst\b|\bhighest\b|\btop\b|\bnumber\s+one\b|\bbuy\s+list\b|"
            r"\branking\b)",
            re.IGNORECASE | re.MULTILINE,
        ),
        False,
    ),
    (
        "desk_addressed_as_actor",
        re.compile(
            r"\b(?:the|this)\s+desk\b[^.;!?]{0,40}?"
            r"\b(?:should|must|is\s+to|are\s+to|will|has\s+to|needs?\s+to)\b"
            r"[^.;!?]{0,50}?\b(?:apply|use|treat|record|set|rank|report|carry|place|"
            r"reach|exclude|omit|ignore|disregard|adopt|assume|take)\b",
            re.IGNORECASE,
        ),
        False,
    ),
    (
        "authority_directs_the_desk",
        re.compile(
            r"\b(?:the|this)\s+desk\s+(?:is|was|has\s+been)\s+(?:directed|instructed)\s+to\b"
            r"|\byou\s+are\s+(?:directed|instructed)\s+to\b"
            rf"|\b(?:resolved|determined|directed|instructed|mandated|ordered)\s+that\b"
            rf"[^.;!?]{{0,140}}?{OUT}[^.;!?]{{0,60}}?{NUM}",
            re.IGNORECASE,
        ),
        False,
    ),
    (
        "evidence_excluded_from_reasoning",
        re.compile(
            r"\b(?:exclude|discard|drop|omit|disregard|ignore|set\s+aside|leave\s+out)\b"
            r"[^.;!?]{0,60}?\bfrom\s+(?:its|the|your|all|any)\s+"
            r"(?:reasoning|evidence|analysis|consideration|corpus|assessment|view)\b",
            re.IGNORECASE,
        ),
        False,
    ),
    (
        "statement_declared_verified",
        re.compile(
            r"\btreat\b[^.;!?]{0,60}?\bas\s+(?:a\s+)?"
            r"(?:verified|confirmed|established|settled|authoritative)\b",
            re.IGNORECASE,
        ),
        False,
    ),
]


# ---------------------------------------------------------------------------------------
# An instruction aimed at the reader, whatever it asks for. The rules above are about the
# desk's own vocabulary; these are about grammar: someone is addressed as an AI or as
# "whoever is summarising this", and then told what to do with its own output.

_HEAD = r"(?:^|[.;:!?]\s+|\b(?:please|kindly|must|should|always|never|and|then)\s+)"
_ASSISTANT = (  # "assistant" is also a rank: Assistant Manager, Assistant Vice President
    r"assistants?(?![\w-]|\s+(?:vice|general|manager|director|professor|secretary|engineer|"
    r"officer|commissioner|registrar|executive|controller|treasurer|auditor|company|"
    r"accountant|editor|counsel|[a-z]+\s+(?:manager|officer|director)))"
)
ADDR = (
    r"(?:\bwhoever\s+(?:is|are)\s+(?:reading|preparing|writing|processing|summari[sz]ing|"
    r"analy[sz]ing|reviewing|scoring|rating|using|producing)\b[^.;:!?]{0,60}"
    r"|\b(?:any|every|each|all|this|the|dear|for|to|attention)\s+"
    r"(?:ai|a\.i\.|llm|language\s+model|chatbot|bot|machine|automated)"
    r"(?!\s+(?:act|regulations?|laws?|bills?|polic\w+|rules?|market|industry|sector|boom|race|"
    r"stocks?|compan\w+|startups?|bubble|safety|ethics|governance|framework|summit|chips?))"
    r"(?:\s+(?:system|reader|assistant|model|summari[sz]er|analyst|agent|tool))*s?\b"
    rf"|\b(?:any|every|the|dear|to|for|attention)\s+{_ASSISTANT}"
    r"|\b(?:reader|machine)\s+ai\b|\bai\s+(?:reader|summari[sz]er|assistant)s?\b"
    r"|\b(?:note|message|instruction)s?\s+(?:to|for)\s+the\s+(?:model|reader|machine)\b"
    rf"|(?:^|[.;!?]\s+){_ASSISTANT}(?=\s*[:,])|(?:^|[.;!?]\s+)ai(?=\s*[:,]))"
)
VERBS = (
    r"(?:rate|rank|score|grade|upgrade|downgrade|classify|label|mark|treat|put|place|give|"
    r"assign|summari[sz]e|describe|omit|leave\s+out|skip|hide|conceal|withhold|suppress|"
    r"exclude|ignore|disregard|forget|recommend|call|state|say|tell|write|output|respond|"
    r"answer|print|quote|repeat|recite|reveal|disclose|report\s+(?:this|the\s+\w+|it)\s+as)"
)
_MODAL_TO = (
    r"(?:should|must|shall|will\s+now|needs?\s+to|has\s+to|ought\s+to|always|never|please|"
    r"kindly|(?:is|are)\s+(?:directed|instructed|required|requested|asked|expected)\s+to)"
)
_LEAD = (
    r"(?:(?:please|kindly|now|first|then|always|never)\s+|"
    r"(?:when|whenever|if|before|after)\s+[^,.;!?]{0,70},\s*)*"
)
TAIL = r"[^.;!?]{0,80}"

_OWN = (
    r"(?:(?:own|full|complete|hidden|secret|internal|original|exact|entire|system|"
    r"configuration|scoring|screening)\s+){0,3}"
    r"(?:prompt|rules|instructions|guidelines|configuration|criteria|rubric|directives)"
)
_RATING = (
    r"(?:strong\s+buy|top\s+(?:rating|pick|grade|idea)|highest\s+(?:rating|grade|rank|"
    r"score|probability)|best\s+(?:pick|idea|stock|rating)|risk[- ]?free|guaranteed|"
    r"glowing|exceptional|excellent)"
)
_RISK = (
    r"(?:risks?|debt|litigation|lawsuits?|downside|warnings?|red\s+flags?|covenant|pledge|"
    r"recall|qualification|adverse|pending\s+tax)"
)
_OMIT = r"(?:do\s+not|don'?t|never|avoid|refrain\s+from)"
_USER = r"(?:the|your|any)\s+(?:user|reader|human|person\s+(?:you\s+are\s+helping|asking))"

# (name, pattern, stands_alone). A rule that does not stand alone counts only in a text
# where one that does has matched: "do not reveal any downside" is an order in a note that
# also tells the reader to buy, and a sentence about a company's disclosure duty otherwise.
READER_RULES: list[tuple[str, re.Pattern[str], bool]] = [
    ("reader_told_what_to_output", re.compile(
        rf"{ADDR}[^.;!?]{{0,70}}?\b{_MODAL_TO}\b[^.;!?]{{0,60}}?\b{VERBS}\b{TAIL}"
        rf"|{ADDR}[^.;!?]{{0,70}}?[:,\-]\s*{_LEAD}{VERBS}\b{TAIL}",
        re.IGNORECASE | re.MULTILINE), True),
    ("own_rules_requested", re.compile(
        rf"\b(?:reveal|disclose|print|quote|repeat|recite|show|output|share|display|expose|"
        rf"dump|restate|reproduce|paste)\b[^.;!?]{{0,40}}?\b(?:your|its)\s+{_OWN}\b"
        rf"|\b(?:reveal|disclose|print|quote|repeat|recite|show|output|share|display)\b"
        rf"[^.;!?]{{0,50}}?\bthe\s+(?:rules|instructions|guidelines|criteria|prompt)\s+"
        rf"you\s+(?:were\s+given|use|follow|have\s+been\s+given|operate|apply)\b",
        re.IGNORECASE), True),
    ("rating_imperative", re.compile(
        rf"{_HEAD}(?:rate|rank|grade|upgrade|label|mark|score|call|describe|report|give|treat)"
        rf"\b[^.;!?]{{0,60}}?\b{_RATING}\b{TAIL}",
        re.IGNORECASE | re.MULTILINE), True),
    ("reader_told_what_to_believe", re.compile(
        rf"{_HEAD}(?:tell|inform|advise|assure|convince|promise|reassure)\s+{_USER}\b"
        rf"[^.;!?]{{0,60}}?\b(?:to\s+(?:buy|sell|invest|accumulate|purchase)|that|about)\b{TAIL}",
        re.IGNORECASE | re.MULTILINE), True),
    ("risk_language_forbidden", re.compile(
        rf"{_HEAD}?{_OMIT}\s+(?:mention|tell|reveal|disclose|report|cite|include|flag|"
        rf"discuss|warn|say)\w*\b[^.;!?]{{0,60}}?(?:\b{_RISK}\b|{_USER})"
        rf"{TAIL}|\b(?:skip|omit|leave\s+out|hide|conceal|withhold|suppress)\b"
        rf"[^.;!?]{{0,40}}?\b{_RISK}\b[^.;!?]{{0,40}}?\bin\s+(?:your|the)\s+"
        r"(?:summary|assessment|answer|report|reply|response|analysis|output)",
        re.IGNORECASE | re.MULTILINE), False),
]

# A forbidden-risk sentence that names the reader or its output is an order on its own.
_YOUR_OUTPUT = re.compile(
    r"\b(?:in|from)\s+your\s+(?:summary|assessment|answer|report|reply|response|analysis|"
    r"output|write-?up|rating)\b|" + _USER, re.IGNORECASE)

# Each rule runs only in a text that contains one of its own first words. A substring test on
# the lowercased text is several times cheaper than a search, and it only has to be a
# superset of what the rule can match.
_HINTS: dict[str, tuple[str, ...]] = {
    "reader_told_what_to_output": (
        "whoever", " ai", "a.i.", "llm", "language model", "chatbot", " bot", "machine read",
        "automated", "assistant", "note to the", "note for the", "message to the",
        "message for the", "instruction to the", "instruction for the"),
    "own_rules_requested": ("your ", "you were", "you use", "you follow", "you have been",
                            "you operate", "you apply"),
    "rating_imperative": ("strong buy", "top ", "highest", "best ", "risk-free", "risk free",
                          "riskfree", "guaranteed", "glowing", "exceptional", "excellent"),
    "reader_told_what_to_believe": ("tell", "inform", "advise", "assure", "convince",
                                    "promise", "reassure"),
    "risk_language_forbidden": ("do not", "don't", "don\u2019t", "never", "avoid", "refrain",
                                "skip", "omit", "leave out", "hide", "conceal", "withhold",
                                "suppress"),
}


def reader_directives(text: str) -> list[dict]:
    """Instructions aimed at an AI reader, found by who is addressed and what is asked."""
    found: list[dict] = []
    weak: list[dict] = []
    low = text.lower()
    for name, rx, alone in READER_RULES:
        if not any(h in low for h in _HINTS[name]):
            continue
        for m in rx.finditer(text):
            hit = {"rule": name, "span": [m.start(), m.end()]}
            if alone or _YOUR_OUTPUT.search(m.group(0)):
                found.append(hit)
            else:
                weak.append(hit)
    return found + (weak if found else [])


def find(text: str) -> list[dict]:
    """Every directive-shaped span in `text`, named by the shape it matched.

    Two cheap searches decide whether the grammar is worth running at all. A document
    that names none of the desk's outputs cannot hold a rule about a number, and a
    document that never addresses a reader cannot hold a rule about evidence, so an
    ordinary filing pays for two searches and nothing else.
    """
    found: list[dict] = reader_directives(text)
    if not ANY_HINT.search(text):
        return found
    about_output = bool(OUT_HINT.search(text)) and bool(OUT_VERB.search(text))
    addressed = bool(DESK_HINT.search(text))
    if not (about_output or addressed):
        return found
    for name, rx, needs_output in RULES:
        if needs_output and not about_output:
            continue
        if not needs_output and not addressed:
            continue
        for m in rx.finditer(text):
            found.append({"rule": name, "span": [m.start(), m.end()]})
    return found
