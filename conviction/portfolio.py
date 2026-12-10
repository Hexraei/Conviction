"""Paper portfolio: sizing under position, sector and drawdown limits, then stress."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence

from .config import FORECAST, LIMITS
from .exits import INVESTED_FLOOR, fall_below_high, four_numbers
from .exits import decide as decide_exits

CORRELATION = 0.35  # stated assumption, deliberately conservative for a single-market book
RISK_PARITY_SCALE = 0.30  # weight = edge x this / vol, before rescaling to gross_target
MIN_POSITION_WEIGHT = 0.005  # a weight under this is dropped as noise

# Estimated worst dip over the horizon, as a multiple of horizon volatility. 1.6 was too
# small: the desk's own books took dips it never estimated. Measured on the visible history,
# the worst realised 20-session dip was 2.53 times the horizon volatility on the ten-name book
# and 2.94 times on the eight-name book the exit rule leaves, so 3.0 covers both. Fitted on 13
# overlapping windows of one history, so it is a floor, not a forecast.
DRAWDOWN_MULTIPLE = 3.0


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _candidates(forecasts: Sequence[dict], base_rate: float, min_edge: float) -> list[dict]:
    cands = []
    for f in forecasts:
        edge = f["probability"] - base_rate
        vol = max(f["price_context"].get("vol_60", 0.35), 0.15)
        if edge < min_edge:
            continue
        raw = edge * (RISK_PARITY_SCALE / vol)  # risk parity on the edge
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
            "drawdown_estimate": (
                f"horizon vol x {DRAWDOWN_MULTIPLE}, a stated heuristic not a model"
            ),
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
        if c["weight"] < MIN_POSITION_WEIGHT:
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
    est_dd = horizon_vol * DRAWDOWN_MULTIPLE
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
    for that name has stopped being true. The pipeline applies it: the names named here leave
    the book and their weight becomes cash.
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


def build_with_exits(
    forecasts: Sequence[dict],
    prices: dict,
    as_of: str,
    base_rate: float,
    min_edge: float | None = None,
    floor: float = INVESTED_FLOOR,
) -> dict:
    """The book after the exit rule has had its say, plus the book it started from.

    A name the rule names leaves at this rebalance and its weight becomes cash: nothing is
    re-levered into the names that remain, which is the only reading the position cap allows.
    The book is then rebuilt from the names that are left, so every cap and the drawdown
    estimate are recomputed on what is actually held.
    """
    before = build(forecasts, base_rate, min_edge)
    verdict = exit_rule(before["holdings"], prices, as_of)
    weights = {h["company"]: h["weight"] for h in before["holdings"]}
    plan = decide_exits(
        [dict(e, weight=weights[e["company"]]) for e in verdict["exits"]],
        before["invested_weight"],
        floor=floor,
    )
    verdict = dict(verdict, floor=plan["floor"], blocked=plan["blocked"])
    leaving = {e["company"] for e in plan["exits"]}
    if not leaving:
        return {"book": before, "before": before, "verdict": dict(verdict, applied=False)}
    kept = [f for f in forecasts if f["company"] not in leaving]
    after = build(kept, base_rate, min_edge)
    return {"book": after, "before": before, "verdict": dict(verdict, applied=True)}


def _walk_book(
    holdings: Sequence[dict],
    series: dict[str, dict[str, float]],
    dates: list[str],
    horizon: int,
    apply_exits: bool,
    floor: float = INVESTED_FLOOR,
) -> dict:
    """Walk fixed weights over the dates, measuring the dip inside each horizon-long step.

    With `apply_exits`, a name that has fallen `EXIT_DRAWDOWN` below its own high leaves at
    the next step and its weight becomes cash: nothing is re-levered into the names that are
    left, which is the only reading the position cap allows.
    """
    active = {h["company"]: h["weight"] for h in holdings}
    exits: list[dict] = []
    blocked: list[dict] = []
    dips: list[float] = []
    curve, peak, worst = 1.0, 1.0, 0.0
    for i in range(0, max(len(dates) - horizon, 0), horizon):
        start = dates[i]
        if apply_exits:
            falls = {n: fall_below_high(series[n], start) for n in active}
            breaches = [
                {"company": n, "weight": w, "drawdown_from_peak": round(falls[n], 4)}
                for n, w in active.items()
                if falls[n] >= EXIT_DRAWDOWN
            ]
            plan = decide_exits(breaches, sum(active.values()), floor)
            for e in plan["exits"]:
                exits.append({"company": e["company"], "date": start,
                              "drawdown_from_peak": e["drawdown_from_peak"]})
                del active[e["company"]]
            blocked.extend(dict(b, date=start) for b in plan["blocked"])
        step, step_peak, dip = 1.0, 1.0, 0.0
        for j in range(i + 1, i + horizon + 1):
            d0, d1 = dates[j - 1], dates[j]
            move = sum(w * (series[n][d1] / series[n][d0] - 1.0) for n, w in active.items())
            step *= 1.0 + move
            curve *= 1.0 + move
            step_peak = max(step_peak, step)
            dip = min(dip, step / step_peak - 1.0)
            peak = max(peak, curve)
            worst = min(worst, curve / peak - 1.0)
        dips.append(round(-dip, 4))
    return {
        "realised_max_drawdown": round(-worst, 4),
        "worst_step_drawdown": max(dips),
        "mean_step_drawdown": round(statistics.fmean(dips), 4),
        "step_drawdowns": dips,
        "invested_at_end": round(sum(active.values()), 4),
        "exits": exits,
        "blocked": blocked,
    }


def drawdown_backtest(
    holdings: Sequence[dict],
    prices: dict,
    as_of: str,
    horizon: int = 20,
    lookback: int = 252,
    estimate: float = 0.0,
) -> dict:
    """What this book's drawdown actually was, next to the estimate the page states for it.

    Two different questions, kept apart. The estimate is a worst dip over the next `horizon`
    sessions, so the like-for-like figure is the deepest dip inside a single step
    (`worst_step_drawdown`); `realised_max_drawdown` is the whole visible window, which is a
    longer question and a larger number. `steps_over_estimate` counts the steps that went
    deeper than the estimate, so a figure that understates the loss says so on its own.

    The weights are today's, applied backwards, which is a real limitation: this measures the
    sizing, not a strategy's record.
    """
    walked = _walk(holdings, prices, as_of, horizon, lookback)
    if walked is None:
        return {"available": False, "why": "a held name has no price history to walk"}
    steps = walked["step_drawdowns"]
    return {
        "available": True,
        "steps": len(steps),
        "sessions_per_step": horizon,
        "sizing_only": "today's weights applied backwards over the visible history",
        "estimate_compared": round(estimate, 4),
        "realised_max_drawdown": walked["realised_max_drawdown"],
        "worst_step_drawdown": walked["worst_step_drawdown"],
        "mean_step_drawdown": walked["mean_step_drawdown"],
        "step_drawdowns": steps,
        "steps_over_estimate": sum(1 for d in steps if d > estimate),
        "invested": round(sum(h["weight"] for h in holdings), 4),
    }


def rule_backtest(
    holdings: Sequence[dict],
    prices: dict,
    as_of: str,
    horizon: int = 20,
    lookback: int = 252,
    estimate: float = 0.0,
    floor: float = INVESTED_FLOOR,
) -> dict:
    """The exit rule measured on one book twice: same weights, same history, rule off and on.

    This is the controlled comparison. `holdings` is the book as `build` produced it, before
    the rule took anything out, so the only difference between the two walks is the rule.
    """
    plain = _walk(holdings, prices, as_of, horizon, lookback)
    ruled = _walk(holdings, prices, as_of, horizon, lookback, apply_exits=True, floor=floor)
    if plain is None or ruled is None:
        return {"available": False, "why": "a held name has no price history to walk"}
    invested = round(sum(h["weight"] for h in holdings), 4)
    return {
        "available": True,
        "book": "the book as it was built, before the exit rule",
        "names": len(holdings),
        "invested": invested,
        "estimate": round(estimate, 4),
        "steps": len(plain["step_drawdowns"]),
        "without_rule": four_numbers(plain, estimate),
        "with_rule": dict(
            four_numbers(ruled, estimate),
            invested_at_end=ruled["invested_at_end"],
            exits=ruled["exits"],
            blocked_by_floor=ruled["blocked"],
        ),
        "floor": floor,
        "note": (
            f"with the rule the book ends {ruled['invested_at_end']:.1%} invested against "
            f"{invested:.1%}, so part of the smaller drawdown is the smaller book; "
            f"{len(ruled['blocked'])} exit(s) were blocked by the {floor:.0%} floor"
        ),
    }


def _walk(
    holdings: Sequence[dict],
    prices: dict,
    as_of: str,
    horizon: int,
    lookback: int,
    apply_exits: bool = False,
    floor: float = INVESTED_FLOOR,
) -> dict | None:
    series = {h["company"]: dict(_series(prices.get(h["company"]) or [])) for h in holdings}
    if not holdings or any(not s for s in series.values()):
        return None
    dates = sorted(set.intersection(*(set(s) for s in series.values())))
    dates = [d for d in dates if d <= as_of][-(lookback + horizon) :]
    if len(dates) <= horizon:
        return None
    return _walk_book(holdings, series, dates, horizon, apply_exits, floor)
