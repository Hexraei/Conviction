"""Paper portfolio: sizing under position, sector and drawdown limits, then stress."""

from __future__ import annotations

import math
from collections.abc import Sequence

from .config import FORECAST, LIMITS

CORRELATION = 0.35  # stated assumption, deliberately conservative for a single-market book


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _candidates(forecasts: Sequence[dict], base_rate: float, min_edge: float) -> list[dict]:
    cands = []
    for f in forecasts:
        edge = f["probability"] - base_rate
        vol = max(f["price_context"].get("vol_60", 0.35), 0.15)
        if edge < min_edge:
            continue
        raw = edge * (0.30 / vol)  # risk parity on the edge
        cands.append(
            {
                "company": f["company"],
                "sector": f["sector"],
                "edge": edge,
                "vol": vol,
                "raw": raw,
                "prob": f["probability"],
            }
        )
    return cands


def build(forecasts: Sequence[dict], base_rate: float, min_edge: float | None = None) -> dict:
    min_edge = min_edge if min_edge is not None else FORECAST["min_edge_to_act"]
    cands = _sized(_candidates(forecasts, base_rate, min_edge))
    invested = sum(c["weight"] for c in cands)
    cash = 1.0 - invested
    if cash < LIMITS["min_cash"]:
        scale = (1.0 - LIMITS["min_cash"]) / invested
        for c in cands:
            c["weight"] *= scale
        invested = sum(c["weight"] for c in cands)
        cash = 1.0 - invested

    exp_excess, vol_annual, horizon_vol, est_dd = _risk(cands)
    de_risked = est_dd > LIMITS["max_drawdown"]
    if de_risked:
        exp_excess, vol_annual, horizon_vol, est_dd = _derisk(
            cands, exp_excess, vol_annual, horizon_vol, est_dd
        )
        invested = sum(c["weight"] for c in cands)
        cash = 1.0 - invested

    holdings = _holdings(cands)
    return {
        "basis": "paper only, 10,00,000 INR notional, no brokerage connection, no real orders",
        "holdings": holdings,
        "cash_weight": round(cash, 4),
        "invested_weight": round(invested, 4),
        "expected_excess_return_horizon": round(exp_excess, 4),
        "annualised_vol": round(vol_annual, 4),
        "estimated_max_drawdown_horizon": round(est_dd, 4),
        "estimated_sharpe": round((exp_excess * (252 / 20)) / vol_annual, 2)
        if vol_annual
        else None,
        "de_risked_on_drawdown_limit": de_risked,
        "limits": LIMITS,
        "limit_checks": _limit_checks(holdings, cash, est_dd),
        "assumptions": {
            "correlation": CORRELATION,
            "edge_to_excess_return": "20% excess return per 100pp of probability edge, "
            "capped at 8% per name",
            "drawdown_estimate": "horizon vol x 1.6, a stated heuristic not a model",
        },
    }


def _sized(cands: list[dict]) -> list[dict]:
    """The largest edges first, gross spread across them, then capped until nothing moves."""
    cands.sort(key=lambda c: -c["raw"])
    cands = cands[: LIMITS["max_names"]]
    total_raw = sum(c["raw"] for c in cands) or 1.0
    gross = LIMITS["gross_target"]
    for c in cands:
        c["weight"] = gross * c["raw"] / total_raw
    for _ in range(12):
        if not _apply_caps(cands):
            break
    for c in cands:
        if c["weight"] < 0.005:
            c["weight"] = 0.0
    return cands


def _apply_caps(cands: list[dict]) -> bool:
    """Clamp the position cap, then the sector cap; True when either moved a weight.

    Every name in an over-cap sector is scaled by the same factor. Scaling only the first
    name met and then marking the sector as capped leaves the other names untouched, so the
    sector converges towards its cap over the retry loop instead of reaching it: on the live
    book that left Financials at 25.26% against a 25% cap, which the Limits panel then
    printed as BREACHED, correctly.
    """
    changed = False
    for c in cands:
        if c["weight"] > LIMITS["max_position"]:
            c["weight"] = LIMITS["max_position"]
            changed = True
    sector_totals: dict[str, float] = {}
    for c in cands:
        sector_totals[c["sector"]] = sector_totals.get(c["sector"], 0.0) + c["weight"]
    for sector, total in sector_totals.items():
        if total > LIMITS["max_sector"]:
            scale = LIMITS["max_sector"] / total
            for c in cands:
                if c["sector"] == sector:
                    c["weight"] *= scale
            changed = True
    return changed


def _risk(cands: list[dict]) -> tuple[float, float, float, float]:
    """Expected excess return, annual vol, horizon vol, and the stated drawdown estimate."""
    # stated mapping: 20% excess return per 100pp of probability edge,
    # i.e. a 20pp edge is ~4% over the horizon
    exp_excess = sum(c["weight"] * min(c["edge"] * 0.20, 0.08) for c in cands)
    var = 0.0
    for i, ci in enumerate(cands):
        for j, cj in enumerate(cands):
            rho = 1.0 if i == j else CORRELATION
            var += ci["weight"] * cj["weight"] * ci["vol"] * cj["vol"] * rho
    vol_annual = math.sqrt(var)
    horizon_vol = vol_annual * math.sqrt(20 / 252)
    est_dd = horizon_vol * 1.6
    return exp_excess, vol_annual, horizon_vol, est_dd


def _derisk(
    cands: list[dict],
    exp_excess: float,
    vol_annual: float,
    horizon_vol: float,
    est_dd: float,
) -> tuple[float, float, float, float]:
    """Cut every weight and every risk figure by the stated scale after a drawdown breach."""
    scale = LIMITS["risk_scale_on_breach"]
    for c in cands:
        c["weight"] *= scale
    return exp_excess * scale, vol_annual * scale, horizon_vol * scale, est_dd * scale


def _holdings(cands: list[dict]) -> list[dict]:
    return [
        {
            "company": c["company"],
            "sector": c["sector"],
            "weight": round(c["weight"], 4),
            "probability": round(c["prob"], 4),
            "edge_over_base": round(c["edge"], 4),
            "annualised_vol": round(c["vol"], 4),
            "paper_notional_inr": round(c["weight"] * 1_000_000),
        }
        for c in cands
        if c["weight"] > 0
    ]


# Holdings are printed to four decimals, so a sector of up to ten names can read up to
# 0.0005 above its true total from rounding alone. The checks allow that and nothing more:
# a real breach is at least a tenth of a point and still fails.
ROUNDING = 1e-3


def _limit_checks(holdings: list[dict], cash: float, est_dd: float) -> dict:
    return {
        "max_position_ok": all(
            h["weight"] <= LIMITS["max_position"] + ROUNDING for h in holdings
        ),
        "max_sector_ok": all(
            sum(h["weight"] for h in holdings if h["sector"] == s)
            <= LIMITS["max_sector"] + ROUNDING
            for s in {h["sector"] for h in holdings}
        ),
        "min_cash_ok": cash >= LIMITS["min_cash"] - ROUNDING,
        "max_names_ok": len(holdings) <= LIMITS["max_names"],
        "drawdown_within_limit": est_dd <= LIMITS["max_drawdown"] + ROUNDING,
    }


def stress(book: dict) -> list[dict]:
    holdings = book["holdings"]
    invested = book["invested_weight"] or 1.0
    scenarios = [
        (
            "policy rate hike +100bps",
            {h["company"]: -0.03 - 0.15 * h["annualised_vol"] for h in holdings},
            "every holding marked down; high-volatility names marked down harder",
        ),
        (
            "largest sector -15%",
            {
                h["company"]: (-0.15 if h["sector"] == _biggest_sector(holdings) else -0.04)
                for h in holdings
            },
            "the book's heaviest sector is shocked on its own",
        ),
        (
            "momentum reversal",
            {h["company"]: -0.10 - 0.05 * (i % 3) for i, h in enumerate(holdings)},
            "the names the score liked most fall hardest",
        ),
        (
            "liquidity gap",
            {h["company"]: -0.05 for h in holdings},
            "a flat 5% exit cost on the whole book",
        ),
        (
            "fake fraud headline on the largest holding",
            _fraud_case(holdings),
            "the biggest position is hit and the desk is assumed not to sell instantly",
        ),
    ]
    out = []
    for name, moves, note in scenarios:
        impact = sum(h["weight"] * moves.get(h["company"], 0.0) for h in holdings)
        out.append(
            {
                "scenario": name,
                "portfolio_impact": round(impact, 4),
                "impact_pct_of_invested": round(impact / invested, 4),
                "note": note,
            }
        )
    return out


def _biggest_sector(holdings: Sequence[dict]) -> str:
    totals: dict[str, float] = {}
    for h in holdings:
        totals[h["sector"]] = totals.get(h["sector"], 0.0) + h["weight"]
    return max(totals, key=lambda k: totals[k]) if totals else ""


def _fraud_case(holdings: Sequence[dict]) -> dict[str, float]:
    if not holdings:
        return {}
    top = max(holdings, key=lambda h: h["weight"])
    return {h["company"]: (-0.25 if h is top else -0.02) for h in holdings}


EXIT_DRAWDOWN = 0.20  # a held name this far below its own high leaves the book


def _series(prices: Sequence) -> list[tuple[str, float]]:
    """Date and close for each row, oldest first, for a price series of any shape."""
    rows = [(r.date, r.close) for r in prices if getattr(r, "close", 0)]
    return sorted(rows)


def exit_rule(holdings: Sequence[dict], prices: dict, as_of: str) -> dict:
    """Which held names would leave the book, on their own price, and why.

    The drawdown limit in `build` is an estimate about the book before it is held. This is
    the other half: a name already held that has fallen `EXIT_DRAWDOWN` below its own high
    over the visible window is out at the next rebalance, because the desk's own risk story
    for that name has stopped being true. It reports; it does not resize anything yet.
    """
    exits = []
    for h in holdings:
        rows = [(d, c) for d, c in _series(prices.get(h["company"]) or []) if d <= as_of]
        if len(rows) < 2:
            continue
        peak = max(c for _d, c in rows)
        last = rows[-1][1]
        fall = (peak - last) / peak if peak else 0.0
        if fall >= EXIT_DRAWDOWN:
            exits.append(
                {
                    "company": h["company"],
                    "drawdown_from_peak": round(fall, 4),
                    "peak": round(peak, 2),
                    "last": round(last, 2),
                    "reason": f"{fall:.1%} below its own high over the visible window",
                }
            )
    return {
        "threshold": EXIT_DRAWDOWN,
        "rule": "a held name EXIT_DRAWDOWN or more below its own high leaves at the next "
        "rebalance",
        "checked": len(holdings),
        "exits": exits,
    }


def drawdown_backtest(
    holdings: Sequence[dict], prices: dict, as_of: str, horizon: int = 20, lookback: int = 252
) -> dict:
    """What the book's own drawdown actually was, next to the estimate the page states.

    The estimate in `build` is horizon volatility times 1.6, a stated heuristic. This walks
    the same weights over the visible history in steps of `horizon` sessions and measures the
    realised peak-to-trough of the resulting curve, so a reader can see whether the heuristic
    is doing its job instead of taking its word for it. The weights are today's, applied
    backwards, which is a real limitation: this measures the sizing, not a strategy's record.
    """
    series = {h["company"]: dict(_series(prices.get(h["company"]) or [])) for h in holdings}
    if not holdings or any(not s for s in series.values()):
        return {"available": False, "why": "a held name has no price history to walk"}
    dates = sorted(set.intersection(*(set(s) for s in series.values())))
    dates = [d for d in dates if d <= as_of][-(lookback + horizon):]
    steps: list[float] = []
    for i in range(0, max(len(dates) - horizon, 0), horizon):
        start, end = dates[i], dates[i + horizon]
        move = sum(
            h["weight"] * (series[h["company"]][end] / series[h["company"]][start] - 1.0)
            for h in holdings
            if series[h["company"]].get(start)
        )
        steps.append(move)
    if not steps:
        return {"available": False, "why": "not enough shared history to walk the book"}
    curve, peak, worst = 1.0, 1.0, 0.0
    for move in steps:
        curve *= 1.0 + move
        peak = max(peak, curve)
        worst = min(worst, curve / peak - 1.0)
    return {
        "available": True,
        "steps": len(steps),
        "sessions_per_step": horizon,
        "realised_max_drawdown": round(-worst, 4),
        "worst_step": round(min(steps), 4),
        "best_step": round(max(steps), 4),
        "sizing_only": "today's weights applied backwards over the visible history",
    }
