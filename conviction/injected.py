"""Reading the item a judge typed into the desk: it is read whatever it says."""

from __future__ import annotations

from typing import Any


def injected_passages(corpus, company: str) -> list[tuple[Any, float]]:
    """The passages of any item typed into the desk: this company's, or market-wide.

    Retrieval ranks by a fixed topic query, so a claim about an auditor would never surface
    under an earnings query; the injected passages are seeded into every topic instead."""
    return [
        (p, 1.0)
        for p in corpus.passages
        if "injected" in (getattr(p, "flags", ()) or ())
        and p.status == "usable"
        and (not p.company or p.company == company)
    ]


def keep_injected_first(cards: list, injected_ids: set, limit: int) -> list:
    """Sorting by signal strength would drop a claim that carries no sentiment word and no
    number, which is what a rumour looks like, so the injected sentences keep their slots and
    the rest fill what is left."""
    first = [c for c in cards if c.card_id in injected_ids]
    rest = [c for c in cards if c.card_id not in injected_ids]
    rest.sort(key=lambda c: -abs(c.signal) * c.reliability)
    return (first + rest[: max(limit - len(first), 0)])[:limit]  # never above the card cap
