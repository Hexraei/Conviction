"""Value at risk and expected shortfall on the paper book, by resampling its own history.

The book's daily return series (today's weights over the committed price history) is cut into
blocks of consecutive sessions and redrawn to build many 20-session paths. The result is a
resample of one history, not a forecast: it cannot show a loss the history did not contain.
"""
from __future__ import annotations

import math
import random
from collections.abc import Sequence

from .portfolio import _series

N_PATHS = 10_000
BLOCK_LENGTH = 5  # keeps a week of volatility clustering together inside each draw
SEED = 20260101  # fixed, so the same history gives the same figures
HORIZON = 20
LOOKBACK = 252
LEVELS = (0.95, 0.99)


def book_returns(holdings: Sequence[dict], prices: dict, as_of: str, lookback: int = LOOKBACK):
    """Daily returns of the fixed-weight book (cash earns nothing), and their dates."""
    series = {h["company"]: dict(_series(prices.get(h["company"]) or [])) for h in holdings}
    if not holdings or any(not s for s in series.values()):
        return [], []
    dates = sorted(set.intersection(*(set(s) for s in series.values())))
    dates = [d for d in dates if d <= as_of][-(lookback + 1) :]
    rets = [
        sum(h["weight"] * (series[h["company"]][d1] / series[h["company"]][d0] - 1.0)
            for h in holdings)
        for d0, d1 in zip(dates, dates[1:], strict=False)
    ]
    return rets, dates[1:]


def _paths(rets: Sequence[float], n_paths: int, block: int, horizon: int, seed: int):
    rng = random.Random(seed)
    last = len(rets) - block
    out = []
    for _ in range(n_paths):
        path: list[float] = []
        while len(path) < horizon:
            start = rng.randint(0, last)
            path += rets[start : start + block]
        total = 1.0
        for r in path[:horizon]:
            total *= 1.0 + r
        out.append(total - 1.0)
    return out


def monte_carlo(
    holdings: Sequence[dict],
    prices: dict,
    as_of: str,
    n_paths: int = N_PATHS,
    block: int = BLOCK_LENGTH,
    seed: int = SEED,
    horizon: int = HORIZON,
) -> dict:
    """VaR and CVaR of the horizon return, as positive loss fractions (0 when no loss)."""
    rets, dates = book_returns(holdings, prices, as_of)
    if len(rets) < block + 1:
        return {"available": False, "why": "too little price history to resample"}
    outcomes = sorted(_paths(rets, n_paths, block, horizon, seed))
    levels = {}
    for level in LEVELS:
        tail = max(math.ceil((1 - level) * n_paths), 1)
        var = outcomes[tail - 1]  # the tail-th worst path
        levels[f"{level:.0%}"] = {
            "var": round(max(-var, 0.0), 4),
            "cvar": round(max(-sum(outcomes[:tail]) / tail, 0.0), 4),
        }
    return {
        "available": True,
        "levels": levels,
        "horizon_sessions": horizon,
        "paths": n_paths,
        "block_length": block,
        "seed": seed,
        "history_returns": len(rets),
        "window": f"{dates[0]} to {dates[-1]}",
        "invested": round(sum(h["weight"] for h in holdings), 4),
        "reading": (
            f"a resample of {len(rets)} daily returns of one history in blocks of {block}, "
            f"not a forecast: {horizon}-session loss that {1 - LEVELS[0]:.0%} of resampled "
            f"paths exceed (VaR) and the average loss across those paths (CVaR); today's "
            f"weights applied backwards"
        ),
    }
