"""Paper portfolio: sizing under position, sector and drawdown limits, then stress."""
from __future__ import annotations

import math
from typing import Dict, List, Sequence

from .config import EDGE_TO_EXCESS, EDGE_TO_EXCESS_CAP, FORECAST, LIMITS

CORRELATION = 0.35      # stated assumption, deliberately conservative for a single-market book


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _exposure_vs_caps(holdings: Sequence[Dict], cash: float, est_dd: float) -> Dict:
    sector_totals: Dict[str, float] = {}
    for h in holdings:
        sector_totals[h["sector"]] = sector_totals.get(h["sector"], 0.0) + h["weight"]
    max_name = max((h["weight"] for h in holdings), default=0.0)
    return {
        "max_position": {"cap": LIMITS["max_position"], "largest_holding": round(max_name, 4),
                         "headroom": round(LIMITS["max_position"] - max_name, 4)},
        "max_sector": {"cap": LIMITS["max_sector"],
                       "sectors": [{"sector": s, "weight": round(w, 4),
                                    "headroom": round(LIMITS["max_sector"] - w, 4)}
                                   for s, w in sorted(sector_totals.items())]},
        "min_cash": {"cap": LIMITS["min_cash"], "actual": round(cash, 4),
                     "surplus": round(cash - LIMITS["min_cash"], 4)},
        "max_names": {"cap": LIMITS["max_names"], "held": len(holdings)},
        "max_drawdown": {"cap": LIMITS["max_drawdown"], "estimated": round(est_dd, 4),
                         "headroom": round(LIMITS["max_drawdown"] - est_dd, 4)},
    }


def build(forecasts: Sequence[Dict], base_rate: float, min_edge: float = None) -> Dict:
    min_edge = min_edge if min_edge is not None else FORECAST["min_edge_to_act"]
    cands = []
    for f in forecasts:
        edge = f["probability"] - base_rate
        vol = max(f["price_context"].get("vol_60", 0.35), 0.15)
        if edge < min_edge:
            continue
        raw = edge * (0.30 / vol)          # risk parity on the edge
        cands.append({"company": f["company"], "sector": f["sector"], "edge": edge,
                      "vol": vol, "raw": raw, "prob": f["probability"]})
    cands.sort(key=lambda c: -c["raw"])
    cands = cands[: LIMITS["max_names"]]
    total_raw = sum(c["raw"] for c in cands) or 1.0
    gross = LIMITS["gross_target"]
    for c in cands:
        c["weight"] = gross * c["raw"] / total_raw
    # caps, applied until stable
    for _ in range(12):
        changed = False
        for c in cands:
            if c["weight"] > LIMITS["max_position"]:
                c["weight"] = LIMITS["max_position"]
                changed = True
        sector_totals: Dict[str, float] = {}
        for c in cands:
            sector_totals[c["sector"]] = sector_totals.get(c["sector"], 0.0) + c["weight"]
        for c in cands:
            if sector_totals[c["sector"]] > LIMITS["max_sector"]:
                scale = LIMITS["max_sector"] / sector_totals[c["sector"]]
                c["weight"] *= scale
                sector_totals[c["sector"]] = LIMITS["max_sector"]
                changed = True
        if not changed:
            break
    for c in cands:
        if c["weight"] < 0.005:
            c["weight"] = 0.0
    invested = sum(c["weight"] for c in cands)
    cash = 1.0 - invested
    if cash < LIMITS["min_cash"]:
        scale = (1.0 - LIMITS["min_cash"]) / invested
        for c in cands:
            c["weight"] *= scale
        invested = sum(c["weight"] for c in cands)
        cash = 1.0 - invested

    # stated mapping: 20% excess return per 100pp of probability edge, i.e. a 20pp edge is ~4% over the horizon
    exp_excess = sum(c["weight"] * min(c["edge"] * EDGE_TO_EXCESS, EDGE_TO_EXCESS_CAP) for c in cands)
    var = 0.0
    for i, ci in enumerate(cands):
        for j, cj in enumerate(cands):
            rho = 1.0 if i == j else CORRELATION
            var += ci["weight"] * cj["weight"] * ci["vol"] * cj["vol"] * rho
    vol_annual = math.sqrt(var)
    horizon_vol = vol_annual * math.sqrt(20 / 252)
    est_dd = horizon_vol * 1.6
    de_risked = False
    if est_dd > LIMITS["max_drawdown"]:
        de_risked = True
        scale = LIMITS["risk_scale_on_breach"]
        for c in cands:
            c["weight"] *= scale
        invested = sum(c["weight"] for c in cands)
        cash = 1.0 - invested
        vol_annual *= scale
        horizon_vol *= scale
        est_dd *= scale
        exp_excess *= scale

    holdings = []
    for c in cands:
        if c["weight"] <= 0:
            continue
        reason = (f"{c['edge']*100:.1f}pp edge at {c['prob']*100:.0f}% beat-the-index probability, "
                  f"vol {c['vol']:.0%}, risk-parity sizing")
        holdings.append({"company": c["company"], "sector": c["sector"],
                         "weight": round(c["weight"], 4),
                         "probability": round(c["prob"], 4),
                         "edge_over_base": round(c["edge"], 4),
                         "annualised_vol": round(c["vol"], 4),
                         "paper_notional_inr": round(c["weight"] * 1_000_000),
                         "size_reason": reason})
    checks = {
        "max_position_ok": all(h["weight"] <= LIMITS["max_position"] + 1e-9 for h in holdings),
        "max_sector_ok": all(sum(h["weight"] for h in holdings if h["sector"] == s) <= LIMITS["max_sector"] + 1e-9
                             for s in {h["sector"] for h in holdings}),
        "min_cash_ok": cash >= LIMITS["min_cash"] - 1e-9,
        "max_names_ok": len(holdings) <= LIMITS["max_names"],
        "drawdown_within_limit": est_dd <= LIMITS["max_drawdown"] + 1e-9,
    }
    return {
        "basis": "paper only, 10,00,000 INR notional, no brokerage connection, no real orders",
        "holdings": holdings,
        "exposure_vs_caps": _exposure_vs_caps(holdings, cash, est_dd),
        "cash_weight": round(cash, 4),
        "invested_weight": round(invested, 4),
        "expected_excess_return_horizon": round(exp_excess, 4),
        "annualised_vol": round(vol_annual, 4),
        "estimated_max_drawdown_horizon": round(est_dd, 4),
        "estimated_sharpe": round((exp_excess * (252 / 20)) / vol_annual, 2) if vol_annual else None,
        "de_risked_on_drawdown_limit": de_risked,
        "limits": LIMITS,
        "limit_checks": checks,
        "assumptions": {"correlation": CORRELATION,
                        "edge_to_excess_return": (f"{EDGE_TO_EXCESS:.0%} excess return per 100pp of probability edge, "
                                                  f"capped at {EDGE_TO_EXCESS_CAP:.0%} per name"),
                        "drawdown_estimate": "horizon vol x 1.6, a stated heuristic not a model"},
    }


def stress(book: Dict) -> List[Dict]:
    holdings = book["holdings"]
    invested = book["invested_weight"] or 1.0
    from .config import SECTOR_RATE_SENSITIVITY

    def _rate_hike_moves() -> Dict[str, float]:
        moves = {}
        for h in holdings:
            beta = SECTOR_RATE_SENSITIVITY.get(h["sector"], 1.0)
            moves[h["company"]] = -0.02 * beta - 0.12 * h["annualised_vol"] * beta
        return moves

    scenarios = [
        ("policy rate hike +100bps", _rate_hike_moves(),
         "per-sector rate sensitivity (Financials hardest, IT lightest) plus vol overlay"),
        ("largest sector -15%", {h["company"]: (-0.15 if h["sector"] == _biggest_sector(holdings) else -0.04)
                                 for h in holdings},
         "the book's heaviest sector is shocked on its own"),
        ("momentum reversal", {h["company"]: -0.10 - 0.05 * (i % 3) for i, h in enumerate(holdings)},
         "the names the score liked most fall hardest"),
        ("liquidity gap", {h["company"]: -0.05 for h in holdings}, "a flat 5% exit cost on the whole book"),
        ("fake fraud headline on the largest holding", _fraud_case(holdings),
         "the biggest position is hit and the desk is assumed not to sell instantly"),
    ]
    out = []
    for name, moves, note in scenarios:
        impact = sum(h["weight"] * moves.get(h["company"], 0.0) for h in holdings)
        out.append({"scenario": name, "portfolio_impact": round(impact, 4),
                    "impact_pct_of_invested": round(impact / invested, 4), "note": note})
    return out


def _biggest_sector(holdings: Sequence[Dict]) -> str:
    totals: Dict[str, float] = {}
    for h in holdings:
        totals[h["sector"]] = totals.get(h["sector"], 0.0) + h["weight"]
    return max(totals, key=totals.get) if totals else ""


def _fraud_case(holdings: Sequence[Dict]) -> Dict[str, float]:
    if not holdings:
        return {}
    top = max(holdings, key=lambda h: h["weight"])
    return {h["company"]: (-0.25 if h is top else -0.02) for h in holdings}
