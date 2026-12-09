"""Probabilities, and the evidence that they are calibrated.

The forecast is a cross-sectional one: for each company, the probability that
its total return beats the anonymised index over the next H trading days. The
score is a weighted blend of price behaviour and screened sentiment; the
probability is that score pushed through a Platt scaling fitted walk-forward on
the visible history only. The sealed window is never touched.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from .adapter import DataAdapter
from .agents import EvidencePack, price_stats, _polarity, _recency_weight
from .config import FORECAST
from .corpus import Corpus, split_sentences
from .manipulation import NEGATIVE_WORDS, POSITIVE_WORDS

FEATURE_WEIGHTS = {
    "momentum_20": 0.9,
    "momentum_60": 0.7,
    "rel_strength_20": 0.8,
    "vol_60": -0.6,
    "drawdown_120": 0.3,
    "volume_trend": 0.2,
    "sentiment": 0.6,
}


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(min(x, 30.0), -30.0)))


def sentiment_by_company(corpus: Corpus, as_of: str) -> Dict[str, float]:
    """Reliability- and recency-weighted polarity of screened text, per company."""
    acc: Dict[str, float] = {}
    wsum: Dict[str, float] = {}
    for p in corpus.passages:
        if p.status != "usable" or not p.company or p.date > as_of:
            continue
        w = p.reliability * _recency_weight(p.date, as_of, 90.0)
        for s in split_sentences(p.text):
            pol = _polarity(s.text)
            if pol == 0:
                continue
            acc[p.company] = acc.get(p.company, 0.0) + pol * w
            wsum[p.company] = wsum.get(p.company, 0.0) + w
    # smoothed, so one loud sentence cannot saturate a name at +1.0
    return {c: acc[c] / (wsum[c] + 3.0) for c in acc if wsum.get(c)}


MACRO_NEGATIVE = {
    "hike", "hikes", "raised", "tightening", "tighten", "withdrawal", "inflation", "slowdown",
    "slowed", "contraction", "weak", "decline", "declined", "pressure", "hawkish", "elevated",
    "shortage", "shock", "risk", "risks", "headwind", "deficit", "sanction",
}
MACRO_POSITIVE = {
    "cut", "cuts", "easing", "stimulus", "dovish", "recovery", "expansion", "accelerated",
    "growth", "strong", "upgrade", "support", "boost", "rebound", "surplus",
}


def _macro_polarity(sentence: str) -> float:
    """Macro events need their own vocabulary: 'growth slowed' is not good news."""
    toks = set(re.findall(r"[a-z]+", sentence.lower()))
    pos = len(toks & MACRO_POSITIVE)
    neg = len(toks & MACRO_NEGATIVE)
    if pos == neg:
        return 0.0
    return (pos - neg) / max(pos + neg, 1)


def macro_tone(corpus: Corpus, as_of: str) -> Tuple[float, List[Dict]]:
    """Market-wide tone from screened macro events, with the sentences that produced it."""
    acc = 0.0
    wsum = 0.0
    used: List[Dict] = []
    for p in corpus.passages:
        if p.kind != "macro" or p.date > as_of:
            continue
        for s in split_sentences(p.text):
            pol = _macro_polarity(s.text)
            if pol == 0:
                continue
            acc += pol * p.reliability
            wsum += p.reliability
            used.append({"doc_id": p.doc_id, "passage_id": p.passage_id,
                         "quote": s.text, "signal": round(pol, 2)})
    tone = acc / (wsum + 2.0) if wsum else 0.0
    return tone, used[:5]


def _price_at(rows, date: str):
    best = None
    for r in rows:
        if r.date <= date:
            best = r
        else:
            break
    return best


def features_at(adapter: DataAdapter, corpus: Corpus, company: str, as_of: str) -> Optional[Dict[str, float]]:
    rows = [r for r in adapter.prices(company) if r.date <= as_of]
    idx = [r for r in adapter.index() if r.date <= as_of]
    if len(rows) < 65:
        return None
    st = price_stats(rows, idx)
    sent = sentiment_by_company(corpus, as_of).get(company, 0.0)
    return {"momentum_20": st.momentum_20, "momentum_60": st.momentum_60,
            "rel_strength_20": st.rel_strength_20, "vol_60": st.vol_60,
            "drawdown_120": st.drawdown_120, "volume_trend": st.volume_trend,
            "sentiment": sent}


def scores(feats: Dict[str, Dict[str, float]]) -> Dict[str, float]:
    """Cross-sectional z-scores, so a score means 'vs the rest of this market'."""
    out: Dict[str, float] = {}
    for name, w in FEATURE_WEIGHTS.items():
        vals = [f[name] for f in feats.values() if name in f]
        if len(vals) < 2:
            continue
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)
        sd = math.sqrt(var) or 1e-9
        for code, f in feats.items():
            if name not in f:
                continue
            out[code] = out.get(code, 0.0) + w * (f[name] - mean) / sd
    return out


def forward_outcome(adapter: DataAdapter, company: str, as_of: str, horizon: int) -> Optional[int]:
    rows = adapter.prices(company)
    idx = adapter.index()
    start = next((i for i, r in enumerate(rows) if r.date > as_of), None)
    if start is None or start + horizon >= len(rows):
        return None
    start_idx = next((i for i, r in enumerate(idx) if r.date > as_of), None)
    if start_idx is None or start_idx + horizon >= len(idx):
        return None
    c0, c1 = rows[start - 1].close, rows[start + horizon].close
    i0, i1 = idx[start_idx - 1].close, idx[start_idx + horizon].close
    return 1 if (c1 / c0) > (i1 / i0) else 0


def walk_forward(adapter: DataAdapter, corpus: Corpus, companies: Sequence[str],
                 as_of: str, horizon: int, step: int = 10, lookback_days: int = 170) -> List[Tuple[float, int]]:
    dates = sorted({r.date for c in companies for r in adapter.prices(c) if r.date <= as_of})
    if not dates:
        return []
    window = dates[-lookback_days:]
    pairs: List[Tuple[float, int]] = []
    for date in window[::step]:
        feats = {}
        for code in companies:
            f = features_at(adapter, corpus, code, date)
            if f:
                feats[code] = f
        if len(feats) < 4:
            continue
        sc = scores(feats)
        for code, s in sc.items():
            y = forward_outcome(adapter, code, date, horizon)
            if y is not None:
                pairs.append((s, y))
    return pairs


def brier(pairs: Sequence[Tuple[float, int]], fn) -> float:
    if not pairs:
        return float("nan")
    return sum((fn(s) - y) ** 2 for s, y in pairs) / len(pairs)


def fit_platt(pairs: Sequence[Tuple[float, int]]) -> Dict:
    """Grid-search the two Platt parameters that minimise Brier on history."""
    if len(pairs) < 30:
        a, b = 0.9, 0.0
        return {"a": a, "b": b, "n": len(pairs), "fitted": False}
    best = (float("inf"), 0.9, 0.0)
    a = 0.2
    while a <= 2.01:
        b = -1.5
        while b <= 1.51:
            score = brier(pairs, lambda s, a=a, b=b: _sigmoid(a * s + b))
            if score < best[0]:
                best = (score, a, b)
            b += 0.25
        a += 0.1
    return {"a": round(best[1], 2), "b": round(best[2], 2), "n": len(pairs), "fitted": True,
            "brier": round(best[0], 4),
            "slope_floor": 0.2,
            "note": ("slope is floored at 0.2 so a score with no measurable skill still produces a "
                     "differentiated call instead of collapsing every name to 50%; the Brier numbers "
                     "above show what that floor costs on the visible history")}


def _mean_sd(values: Sequence[float]) -> Tuple[float, float]:
    n = len(values)
    if n < 2:
        return (values[0] if values else 0.0), 0.0
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    return mean, math.sqrt(var)


def calibration_report(adapter: DataAdapter, corpus: Corpus, companies: Sequence[str],
                       as_of: str, horizon: int, step: int = 10) -> Dict:
    pairs = walk_forward(adapter, corpus, companies, as_of, horizon, step=step)
    platt = fit_platt(pairs)
    base_rate = (sum(y for _, y in pairs) / len(pairs)) if pairs else 0.5
    a, b = platt["a"], platt["b"]
    errors_cal = [(_sigmoid(a * s + b) - y) ** 2 for s, y in pairs]
    errors_raw = [(_sigmoid(s) - y) ** 2 for s, y in pairs]
    errors_coin = [(0.5 - y) ** 2 for s, y in pairs]
    cal_mean, cal_sd = _mean_sd(errors_cal)
    coin_mean, _ = _mean_sd(errors_coin)
    # Overlapping windows: 20-session outcomes sampled every `step` dates are not independent
    # bets, so the effective sample is scaled down by the overlap factor.
    n = len(pairs)
    n_eff = max(n * step / horizon, 1.0) if n else 0.0
    se = (cal_sd / math.sqrt(n_eff)) if n_eff else float("nan")
    skill = coin_mean - cal_mean
    if not n:
        reading = "no resolved history: the score cannot be checked on this bundle"
    elif skill > se and skill > 0:
        reading = (f"the score beat a coin flip by {skill:.4f} on this history, about "
                   f"{skill / se:.1f} standard errors: weak but real evidence of skill")
    else:
        reading = (f"the score did not beat a coin flip by more than one standard error on this "
                   f"history ({skill:+.4f} +/- {se:.4f}): no measurable skill, stated rather than hidden")
    bins: Dict[str, Dict[str, int]] = {}
    for s, y in pairs:
        prob = _sigmoid(a * s + b)
        bucket = f"{min(int(prob * 5) * 20, 80)}-{min(int(prob * 5) * 20 + 20, 100)}%"
        entry = bins.setdefault(bucket, {"n": 0, "hits": 0})
        entry["n"] += 1
        entry["hits"] += y
    reliability = [{"bucket": k, "n": v["n"], "observed_rate": round(v["hits"] / v["n"], 3)}
                   for k, v in sorted(bins.items())]
    return {"platt": platt, "base_rate": round(base_rate, 4),
            "observations": n, "effective_sample": round(n_eff, 1),
            "brier": {"coin_flip_0_5": round(coin_mean, 4) if n else None,
                      "uncalibrated": round(sum(errors_raw) / n, 4) if n else None,
                      "calibrated": round(cal_mean, 4) if n else None},
            "brier_standard_error": round(se, 4) if n else None,
            "skill_vs_coin_flip": round(skill, 4) if n else None,
            "reading": reading,
            "reliability_buckets": reliability,
            "method": (f"walk-forward over history available at the run date only: score computed at each date "
                       f"with data up to that date, outcome resolved {horizon} sessions later against the "
                       f"NIFTY 50, dates sampled every {step} sessions")}


def build_forecast(adapter: DataAdapter, corpus: Corpus, packs: Dict[str, EvidencePack],
                   as_of: str) -> Tuple[List[Dict], Dict]:
    horizon = FORECAST["horizon_days"]
    companies = list(packs.keys())
    feats = {}
    for code in companies:
        f = features_at(adapter, corpus, code, as_of)
        if f:
            feats[code] = f
    sc = scores(feats)
    cal = calibration_report(adapter, corpus, companies, as_of, horizon)
    a, b = cal["platt"]["a"], cal["platt"]["b"]
    tone, macro_sources = macro_tone(corpus, as_of)
    tilt = round(0.45 * tone, 4)
    cal["macro_tone"] = {"tone": round(tone, 4), "tilt_applied_to_every_score": tilt,
                         "sources": macro_sources,
                         "note": ("a market-wide shock moves every name's probability in the same "
                                  "direction; relative ranking is unchanged, the book de-risks")}
    records = []
    for code, s in sc.items():
        p = min(max(_sigmoid(a * (s + tilt) + b), FORECAST["min_prob"]), FORECAST["max_prob"])
        pack = packs[code]
        records.append({
            "company": code, "sector": pack.sector, "score": round(s, 4),
            "probability": round(p, 4),
            "event": FORECAST["event"].format(h=horizon),
            "resolution": (f"resolves at the close {horizon} trading days after the dataset cutoff: "
                           f"{code} cumulative return versus the anonymised index over that window"),
            "drivers": pack.cards and [{"claim": c.quote, "doc_id": c.doc_id,
                                        "passage_id": c.passage_id, "signal": round(c.signal, 2)}
                                       for c in pack.cards[:5]] or [],
            "price_context": pack.stats.to_dict(),
        })
    records.sort(key=lambda r: -r["probability"])
    return records, cal
