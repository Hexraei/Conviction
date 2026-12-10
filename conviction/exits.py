"""The exit rule's floor: a rule that empties the book always improves its own number.

A name that has fallen 20% below its own high is meant to leave because the risk story for
that name stopped being true, not because cash makes a drawdown look better. Without a floor
the rule can win a comparison by holding cash, so the book stays at least half invested: a
name the rule names stays when taking it out would put the book under that line, and the exit
is reported as blocked by the floor so the count is visible rather than silently dropped.
"""

from __future__ import annotations

from collections.abc import Sequence

INVESTED_FLOOR = 0.50  # the rule may not leave less than this share of the book invested


def fall_below_high(series: dict[str, float], start: str) -> float:
    """How far a name's close at `start` sits below its own high up to that date."""
    rows = [close for date, close in series.items() if date <= start]
    if len(rows) < 2 or not max(rows):
        return 0.0
    return (max(rows) - rows[-1]) / max(rows)


def decide(breaches: Sequence[dict], invested: float, floor: float = INVESTED_FLOOR) -> dict:
    """Split the breaching names into the ones that leave and the ones the floor keeps.

    `breaches` is in book order, best ranked first, each carrying a `weight`. Names are taken
    out in that order until the next one would put the book under `floor`; that name and every
    one after it stay, so the strongest names are the ones kept.
    """
    leaving = list(breaches)
    blocked: list[dict] = []
    for breach in breaches:
        if invested - sum(b["weight"] for b in leaving) >= floor:
            break
        leaving.remove(breach)
        blocked.append(dict(breach, blocked_by="invested floor"))
    return {
        "floor": floor,
        "invested_after": round(invested - sum(b["weight"] for b in leaving), 4),
        "exits": leaving,
        "blocked": blocked,
    }


def four_numbers(walked: dict, estimate: float) -> dict:
    """The four figures a walked book is compared on, so both walks are reported the same way."""
    return {
        "realised_max_drawdown": walked["realised_max_drawdown"],
        "worst_step_drawdown": walked["worst_step_drawdown"],
        "mean_step_drawdown": walked["mean_step_drawdown"],
        "steps_over_estimate": sum(1 for d in walked["step_drawdowns"] if d > estimate),
    }
