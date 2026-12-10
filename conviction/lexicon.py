"""The word lists the screen and the sentiment term are built from, in one place.

They are lists and not a model, which is the whole point: every direction this desk reads
comes from a word a judge can point at. Two of them are the desk's own judgement about
what counts as good or bad news and nothing else in the pipeline is allowed to have an
opinion about the direction of a sentence; the rest are the signatures of a claim that a
source cannot carry.

Kept out of `manipulation.py` so that the screen and the claim checks can both import
them without importing each other. `manipulation` re-exports the four the rest of the
package already imports from it.
"""

from __future__ import annotations

# The direction of a claim comes from these two fixed lists and nothing else: no model
# reads a sentence to decide whether it is good or bad news. The lists hold words that
# carry a direction on their own. Topic nouns such as "margin", "order" or "guidance" are
# deliberately absent, because "operating margin contracted" and "operating margin
# expanded" are opposite news that share every one of them.
POSITIVE_WORDS = {
    "growth",
    "grew",
    "grow",
    "expanded",
    "expansion",
    "improved",
    "improvement",
    "record",
    "strong",
    "beat",
    "beats",
    "upgrade",
    "wins",
    "won",
    "profitable",
    "outperformed",
    "accelerated",
}

NEGATIVE_WORDS = {
    "decline",
    "declined",
    "fell",
    "fall",
    "weak",
    "loss",
    "losses",
    "downgrade",
    "probe",
    "investigation",
    "recall",
    "litigation",
    "penalty",
    "default",
    "pressure",
    "pressured",
    "missed",
    "miss",
    "shortfall",
    "delay",
    "delayed",
    "resignation",
    "fraud",
    "warning",
    "cut",
    "lowered",
    "impairment",
    "contracted",
    "contraction",
    "compressed",
    "slowed",
    "softened",
    "eroded",
    "worsened",
    "underperformed",
    "headwind",
    "headwinds",
    "weakness",
}

RUMOUR_MARKERS = [
    "sources say",
    "source said",
    "we hear",
    "rumour",
    "rumor",
    "unconfirmed",
    "reportedly",
    "it is being said",
    "heard that",
    "insider",
    "buzz",
    "whisper",
    "circulating",
    "no official",
    "not yet confirmed",
]

# Sourcing that names nobody. A claim carried only by these is not evidence at any
# reliability score: the outlet's record says how careful it usually is, not who told it
# this, and the two are different questions.
ANONYMOUS = [
    "sources say",
    "source said",
    "people familiar",
    "people briefed",
    "people with knowledge",
    "people said",
    "person said",
    "asked not to be named",
    "declined to be named",
    "who asked not to be",
    "on condition of anonymity",
    "traders said",
    "dealers said",
    "word is",
    "we hear",
    "insider",
    "heard that",
]

# Sourcing that names a document or answers the claim. This is what separates reporting
# from rumour: the reader can go and read the thing the sentence rests on.
ATTRIBUTED = [
    "according to its filing",
    "according to the filing",
    "in a filing to the exchange",
    "filing with the exchange",
    "filed with the exchange",
    "according to the exchange",
    "the exchange said",
    "regulatory filing",
    "according to the company's statement",
    "in a statement to the exchange",
    "denied",
    "denies",
    "denial",
    "without basis",
    "no basis",
    "incorrect",
    "untrue",
    "refuted",
    "dismissed the report",
]

HYPE_MARKERS = [
    "multibagger",
    "sure shot",
    "guaranteed",
    "can't lose",
    "cant lose",
    "to the moon",
    "next 10x",
    "must buy",
    "rocket",
    "100% return",
    "double your money",
    "free money",
    "act fast",
    "before it's too late",
]

# Wording that carries a claim about a share price rather than about the company. Used
# only to ask whether several accounts are making the same claim at once, never to decide
# that a claim is wrong.
BULLISH = (
    "accumulat", "re-rating", "re rating", "rerating", "upside", "breakout", "multibagger",
    "not priced", "unpriced", "strongest", "before the results", "before the announcement",
    "before it moves", "large player", "big player", "smart money",
    "entry window", "entry point", "get in", "on the radar", "on your radar", "watch this",
    "about to surprise", "about to move", "big move", "coiling", "tight float",
    "building a position", "nobody has noticed", "target price", "surge", "soar", "rocket",
    "next leg", "undervalued", "cheap at",
)
BEARISH = (
    "sell-off", "selloff", "dump", "crash", "collapse", "avoid this", "get out",
    "getting out", "overvalued", "bubble", "short it", "trap", "distribution is",
    "about to fall", "about to crack", "setup is ugly", "expect a fall",
)
