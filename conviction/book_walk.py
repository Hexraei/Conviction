"""The paper book, walked forward: what it would have returned, from committed data only.

The calibration is scored on dates it was not fitted on. This does the same for the book. At
each rebalance date the score is computed from information up to that date, mapped to a
probability by a Platt curve fitted on earlier dates only (with the embargo), sized by the
same `portfolio.build` the page uses, and held for one horizon. The windows are the
calibration's own dates, thinned to one per horizon so that they do not overlap and the
returns can be compounded.

What it is not: it scores each name with the rule-based score, not with the model's argued
cases, because those exist for today only. Cash earns nothing, and there are no costs.
"""
from __future__ import annotations

import math
import statistics
from collections.abc import Sequence

from . import portfolio
from .forecast import (
    _sigmoid,
    features_at,
    fit_platt,
    forward_outcome,
    scores,
    sentiment_by_company,
)

TRADING_DAYS = 252


def _dates(adapter, companies: Sequence[str], as_of: str, step: int, lookback: int) -> list[str]:
    every = sorted({r.date for c in companies for r in adapter.prices(c) if r.date <= as_of})
    return every[-lookback:][::step]


def _closes(adapter, code: str) -> dict[str, float]:
    return {r.date: r.close for r in adapter.prices(code)}


def _daily(adapter, weights: dict[str, float], start: str, horizon: int, series, idx) -> list:
    """Daily (book, index) returns over the `horizon` sessions after `start`."""
    days = [d for d in idx if d > start][: horizon + 1]
    prev = start
    out = []
    for d in days[:horizon]:
        book = sum(w * (series[c][d] / series[c][prev] - 1.0) for c, w in weights.items())
        out.append((book, idx[d] / idx[prev] - 1.0))
        prev = d
    return out


def _curve_stats(returns: Sequence[float]) -> dict:
    level, peak, worst = 1.0, 1.0, 0.0
    for r in returns:
        level *= 1.0 + r
        peak = max(peak, level)
        worst = min(worst, level / peak - 1.0)
    sd = statistics.pstdev(returns) if len(returns) > 1 else 0.0
    mean = statistics.fmean(returns) if returns else 0.0
    return {
        "return": round(level - 1.0, 4),
        "sharpe": round(mean / sd * math.sqrt(TRADING_DAYS), 2) if sd else None,
        "max_drawdown": round(-worst, 4),
    }


def _forecasts(feats: dict, sc: dict, platt: dict, sectors: dict) -> list[dict]:
    return [
        {
            "company": c,
            "sector": sectors.get(c, "?"),
            "probability": _sigmoid(platt["a"] * s + platt["b"]),
            "price_context": {"vol_60": feats[c]["vol_60"]},
        }
        for c, s in sc.items()
    ]


def walk_book(adapter, corpus, companies: Sequence[str], as_of: str, horizon: int,
              step: int = 10, lookback: int = 170) -> dict:
    """Return, Sharpe and maximum drawdown of the book and of the index over the same days."""
    sectors, idx = adapter.sectors(), {r.date: r.close for r in adapter.index()}
    series = {c: _closes(adapter, c) for c in companies}
    dates = _dates(adapter, companies, as_of, step, lookback)
    lag = -(-horizon // step)
    history: list[list[tuple[float, int]]] = []
    plan: list[tuple[str, dict]] = []
    for _t, date in enumerate(dates):
        sent = sentiment_by_company(corpus, date)
        feats = {c: f for c in companies if (f := features_at(adapter, sent, c, date))}
        if len(feats) < 4:
            continue
        sc = scores(feats)
        pairs = [(s, y) for c, s in sc.items()
                 if (y := forward_outcome(adapter, c, date, horizon)) is not None]
        train = [p for block in history[: max(len(history) - lag + 1, 0)] for p in block]
        history.append(pairs)
        if len(train) < 30:
            continue
        base = sum(y for _, y in train) / len(train)
        book = portfolio.build(_forecasts(feats, sc, fit_platt(train), sectors), base)
        weights = {h["company"]: h["weight"] for h in book["holdings"]}
        if pairs:  # only dates whose horizon has fully resolved can be scored
            plan.append((date, weights))
    book_r: list[float] = []
    index_r: list[float] = []
    windows = 0
    last_end = ""
    ends: list[str] = []
    for date, weights in plan:
        if last_end and date < last_end:
            continue  # the previous holding period is still running: no overlap
        days = _daily(adapter, weights, date, horizon, series, idx)
        if len(days) < horizon:
            continue
        book_r += [b for b, _ in days]
        index_r += [i for _, i in days]
        windows += 1
        last_end = [d for d in sorted(idx) if d > date][horizon - 1]
        ends.append(last_end)
    return {
        "windows": windows,
        "first_date": plan[0][0] if plan else None,
        "last_date": ends[-1] if ends else None,
        "horizon_days": horizon,
        "sessions": len(book_r),
        "book": _curve_stats(book_r),
        "index": _curve_stats(index_r),
    }
