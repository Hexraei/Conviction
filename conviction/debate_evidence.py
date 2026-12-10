"""How a debating side picks what it quotes, when the polarity screen found nothing.

A live pull is headlines, and a headline says the news in market words ("shares slip",
"volumes jump") that the filing-language polarity lists in `manipulation.py` deliberately
do not carry. This module answers one question: given the verified statements the desk
holds for a company, which one does each side argue from, and what does the reader see?

Nothing here can move a number. The probability is fixed by the scoring code before the
debate runs, the stance band comes from the probability, and the text these helpers
produce is display only: `Argument.text`, which the model is prompted with and which is
its cache key, is left exactly as it was.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .agents import EvidenceCard

# Market-report wording, which is not filing wording. `manipulation.POSITIVE_WORDS` and
# `NEGATIVE_WORDS` are built from the verbs a filing uses (expanded, contracted,
# impairment); a headline reports the same news as "shares jump" or "volumes crash", and
# those words are deliberately absent from the polarity lists so a headline cannot move a
# probability. These two sets only decide which verified statement a side quotes when the
# polarity lists found nothing, and they never set a probability, a stance band or the
# risk discount.
HEADLINE_UP = frozenset(
    """above beat beats brand buy collaboration dividend expand expands expansion gain gains
    greenlight greenlights grew grow growth high highs hit hits increase increases invest
    investment jump jumps new order orders outperform partnership peak profit profits rally
    record revenue rise rises rose sales surge surges target up upgrade value volume
    volumes win wins""".split()
)
HEADLINE_DOWN = frozenset(
    """below chairman crash crashes cut cuts decline declines down downgrade drop drops fall
    falls fell investigation loss losses low lows penalty probe resign resigns resignation
    retire retires sell selloff slip slips tenure underperform underperformed volatile
    weakness weak""".split()
)
_EVENT = re.compile(
    r"\b(?:acquires?|appoints?|beats?|begins?|becomes?|buys?|crashes?|cuts?|declines?|drops?|"
    r"ends?|enters?|expands?|falls?|fell|gains?|gets?|greenlights?|grows?|grew|hits?|increases?|"
    r"invests?|jumps?|launches?|partners?|remains?|resigns?|retires?|rises?|rose|sells?|sees?|"
    r"slips?|surges?|takes?|targets?|wins?)\b",
    re.IGNORECASE,
)
_UP_NUMBER = re.compile(r"\b(?:up|higher|above)\b[^.]{0,12}\d", re.IGNORECASE)
_DOWN_NUMBER = re.compile(r"\b(?:down|lower|below)\b[^.]{0,12}\d", re.IGNORECASE)


def cited(cards, limit: int = 2) -> str:
    """The verified sentences a side argues from, quoted with their passage ids."""
    return " ".join(f'"{c.quote}" [{c.passage_id}]' for c in cards[:limit])


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z][a-z-]*", text.lower()))


def _reports_event(quote: str) -> bool:
    """Whether the sentence says something happened, rather than naming a page.

    A live pull is mostly navigation text ("Share Price - Live NSE", "Option Chain"),
    which quotes cleanly and argues nothing, and a long line split in the middle leaves
    fragments ("1 Position With 210% Increase..."). A statement counts as an event when
    it starts like a sentence and carries one of the market-report verbs below, or a
    number that moves.
    """
    if not quote[:1].isupper():
        return False
    if _EVENT.search(quote):
        return True
    return bool(_UP_NUMBER.search(quote) or _DOWN_NUMBER.search(quote))


def split_by_side(cards, company: str) -> tuple[list, list]:
    """Sort the statements the desk holds into the ones that read for each side.

    A statement goes to one side only, so the two panels never show the reader the same
    sentence twice. Sales, orders, investment, a rating action and a share that rose read
    for holding; a slip, a crash, a resignation, a probe and a volatile share read against.
    A sentence that names both is given to the bear: it is the side that has to answer, and
    a report that carries damage is a fair thing to answer with.

    This is not a second polarity score. It decides which verified sentence a side quotes
    when the filing-language lists found nothing, and it never reaches a probability, a
    stance band or the risk discount.
    """
    lead = company.lower().replace(" ", "")
    favouring: list[tuple[int, int, EvidenceCard]] = []
    against: list[tuple[int, int, EvidenceCard]] = []
    for card in cards:
        if not _reports_event(card.quote):
            continue
        # a headline leads with its subject, so a statement that opens with this company
        # is about this company; "Eternal surpasses ITC" is not ITC's own case
        flat = card.quote.lower().replace(" ", "")
        named = 2 if lead and lead in flat[:40] else 1 if lead and lead in flat else 0
        words = _tokens(card.quote)
        up = len(words & HEADLINE_UP)
        down = len(words & HEADLINE_DOWN)
        if up > down:
            favouring.append((named, up - down, card))
        elif down:
            against.append((named, down - up, card))
    return _best(favouring), _best(against)


def _best(scored: list[tuple[int, int, EvidenceCard]], limit: int = 2) -> list:
    """The statements about this company first, then the most on-topic, then the surest."""
    scored = sorted(scored, key=lambda row: row[2].date, reverse=True)
    scored = sorted(scored, key=lambda row: (-row[0], -row[1], -row[2].reliability))
    return [card for _named, _score, card in scored[:limit]]


def reads_for(quote: str) -> bool:
    """Whether a sentence says something that reads for holding the name.

    A number is neutral: a results table whose every figure is up is not a bear case, and
    a list of flat figures is not a bull case. The sentence has to carry directional
    wording (or a move with a direction in it), the same market-report vocabulary
    `split_by_side` uses, and it never sets a probability.
    """
    return bool(_tokens(quote) & HEADLINE_UP) or bool(_UP_NUMBER.search(quote))


def reads_against(quote: str) -> bool:
    """Whether a sentence says something that reads against holding the name."""
    return bool(_tokens(quote) & HEADLINE_DOWN) or bool(_DOWN_NUMBER.search(quote))


def evidence_weight(cards) -> float:
    """How much verified material a side stands on: the reliabilities it quotes.

    A side that found no directional wording is scored on what it had to argue from
    instead of scoring zero, so the judge's balance says which side stood on more
    evidence. It does not touch the probability, which the scoring code fixes before
    the debate runs, or the stance band, which comes from the probability.
    """
    return float(sum(c.reliability for c in cards))


REJECT_WORDS = 15


def _short(quote: str, words: int = REJECT_WORDS) -> str:
    """The opening of a rejected sentence, cut at a word boundary, so it reads as evidence
    of the screen rather than as the case the side just said it does not have."""
    parts = quote.split()
    if len(parts) <= words:
        return quote.rstrip(" .")
    return " ".join(parts[:words]).rstrip(" ,;:.") + " ..."


def case_sentence(picks, cards, side: str) -> str:
    """The sentence a reader sees under a side, shown beside its quotes.

    Kept out of `text`, which is what the model is prompted with and what its cache key
    is built from: only the display gains this sentence, so a recorded reply still
    matches. When the side found nothing to quote it says what it screened and that none
    of it reads its way, rather than leaving the reader to guess.
    """
    if picks:
        return f"It argues from these verified statements: {cited(picks)}"
    if cards:
        return (
            f'Screened and rejected: "{_short(cards[0].quote)}" carries no directional claim.'
        )
    return ""


# A filing is mostly compliance: the auditor's opening, the regulation it is filed under,
# the listing obligation, the signature block. Those sentences quote cleanly, carry a
# sentiment score like any other, and argue nothing about the business, so they are kept
# out of the argument pool rather than becoming a side's case.
BOILERPLATE = (
    "we have audited",
    "we conducted our audit",
    "basis for opinion",
    "in our opinion",
    "the accompanying standalone",
    "the accompanying statement",
    "in accordance with the standards on auditing",
    "institute of chartered accountants",
    "regulation 33",
    "regulation 52",
    "regulation 63",
    "sebi (listing obligations",
    "listing obligations and disclosure requirements",
    "for and on behalf of the board",
    "registered office",
    "cin:",
    "table of contents",
    "annexure",
    "this is to inform you that the company has submitted",
)


def is_boilerplate(quote: str) -> bool:
    """Whether a sentence is filing furniture rather than a statement about the business."""
    low = " ".join(quote.lower().split())
    return any(marker in low for marker in BOILERPLATE)


NO_BULL_CASE = "No positive evidence survived screening for this name."
NO_BEAR_CASE = "No negative evidence survived screening for this name."
