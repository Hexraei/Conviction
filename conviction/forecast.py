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


MIN_TRAIN_PAIRS = 30                     # below this the fit is noise, so no fit is made
SHRINK_GRID = [i / 20 for i in range(21)]   # 0 = always the base rate, 1 = the fitted curve as it is


def walk_forward_blocks(adapter: DataAdapter, corpus: Corpus, companies: Sequence[str],
                        as_of: str, horizon: int, step: int = 10,
                        lookback_days: int = 170) -> List[Tuple[str, List[Tuple[float, int]]]]:
    """Resolved (score, outcome) pairs grouped by the date the score was computed, oldest first."""
    dates = sorted({r.date for c in companies for r in adapter.prices(c) if r.date <= as_of})
    blocks: List[Tuple[str, List[Tuple[float, int]]]] = []
    for date in dates[-lookback_days:][::step]:
        feats = {}
        for code in companies:
            f = features_at(adapter, corpus, code, date)
            if f:
                feats[code] = f
        if len(feats) < 4:
            continue
        pairs = []
        for code, score in scores(feats).items():
            y = forward_outcome(adapter, code, date, horizon)
            if y is not None:
                pairs.append((score, y))
        blocks.append((date, pairs))
    return blocks


def walk_forward(adapter: DataAdapter, corpus: Corpus, companies: Sequence[str],
                 as_of: str, horizon: int, step: int = 10, lookback_days: int = 170) -> List[Tuple[float, int]]:
    blocks = walk_forward_blocks(adapter, corpus, companies, as_of, horizon, step, lookback_days)
    return [pair for _, block in blocks for pair in block]


def brier(pairs: Sequence[Tuple[float, int]], fn) -> float:
    if not pairs:
        return float("nan")
    return sum((fn(s) - y) ** 2 for s, y in pairs) / len(pairs)


def fit_platt(pairs: Sequence[Tuple[float, int]]) -> Dict:
    """Grid-search the two Platt parameters that minimise Brier on `pairs`.

    The slope may fall to zero: a score with no skill is allowed to say so. How far to trust
    the fitted curve is decided separately, by `choose_shrinkage`, out of sample.
    """
    if len(pairs) < MIN_TRAIN_PAIRS:
        return {"a": 0.9, "b": 0.0, "n": len(pairs), "fitted": False}
    best = (float("inf"), 0.0, 0.0)
    for i in range(21):
        a = i / 10
        for j in range(13):
            b = -1.5 + j * 0.25
            score = brier(pairs, lambda s, a=a, b=b: _sigmoid(a * s + b))
            if score < best[0]:
                best = (score, a, b)
    return {"a": round(best[1], 2), "b": round(best[2], 2), "n": len(pairs), "fitted": True,
            "brier": round(best[0], 4)}


def shrink(p: float, base_rate: float, k: float) -> float:
    """Pull a probability toward the base rate: k=1 keeps it, k=0 is the base rate."""
    return base_rate + k * (p - base_rate)


def _mean_sd(values: Sequence[float]) -> Tuple[float, float]:
    n = len(values)
    if n < 2:
        return (values[0] if values else 0.0), 0.0
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    return mean, math.sqrt(var)


def choose_shrinkage(blocks: Sequence[Tuple[str, List[Tuple[float, int]]]], horizon: int, step: int) -> Optional[Dict]:
    """Pick the shrinkage toward the base rate by walk-forward, out of sample.

    For each date block, the curve and the base rate are fitted on earlier blocks only, and
    only on blocks whose outcomes had already resolved by that date (an embargo of
    horizon/step blocks). Every candidate shrinkage is scored on the block it did not see.
    """
    lag = -(-horizon // step)
    errors = {k: [] for k in SHRINK_GRID}
    coin: List[float] = []
    for t, (_, test) in enumerate(blocks):
        train = [pair for _, block in blocks[:max(t - lag + 1, 0)] for pair in block]
        if len(train) < MIN_TRAIN_PAIRS or not test:
            continue
        fit = fit_platt(train)
        base = sum(y for _, y in train) / len(train)
        for score, y in test:
            raw = _sigmoid(fit["a"] * score + fit["b"])
            coin.append((0.5 - y) ** 2)
            for k in SHRINK_GRID:
                errors[k].append((shrink(raw, base, k) - y) ** 2)
    if not coin:
        return None
    means = {k: sum(e) / len(e) for k, e in errors.items()}
    best = min(SHRINK_GRID, key=lambda k: (round(means[k], 6), k))     # a tie goes to more shrinkage
    return {"k": best, "errors": errors[best], "coin_errors": coin, "by_k": means}


def calibration_report(adapter: DataAdapter, corpus: Corpus, companies: Sequence[str],
                       as_of: str, horizon: int, step: int = 10) -> Dict:
    blocks = walk_forward_blocks(adapter, corpus, companies, as_of, horizon, step)
    pairs = [pair for _, block in blocks for pair in block]
    n = len(pairs)
    base_rate = (sum(y for _, y in pairs) / n) if n else 0.5
    platt = fit_platt(pairs)
    chosen = choose_shrinkage(blocks, horizon, step) if platt["fitted"] else None
    k = chosen["k"] if chosen else 1.0
    a, b = platt["a"], platt["b"]

    def calibrated(score: float) -> float:
        return shrink(_sigmoid(a * score + b), base_rate, k)

    errors_raw = [(_sigmoid(s) - y) ** 2 for s, y in pairs]
    errors_in = [(calibrated(s) - y) ** 2 for s, y in pairs]
    errors_cal = chosen["errors"] if chosen else errors_in         # out of sample whenever it can be
    errors_coin = chosen["coin_errors"] if chosen else [(0.5 - y) ** 2 for _, y in pairs]
    cal_mean, cal_sd = _mean_sd(errors_cal)
    coin_mean, _ = _mean_sd(errors_coin)
    # Overlapping windows: 20-session outcomes sampled every `step` dates are not independent
    # bets, so the effective sample is scaled down by the overlap factor.
    m = len(errors_cal)
    n_eff = max(m * step / horizon, 1.0) if m else 0.0
    se = (cal_sd / math.sqrt(n_eff)) if n_eff else float("nan")
    skill = coin_mean - cal_mean
    where = "out of sample" if chosen else "in sample"
    if not n:
        reading = "no resolved history: the score cannot be checked on this bundle"
    elif skill > se and skill > 0:
        reading = (f"the calibrated score beat a coin flip {where} by {skill:.4f}, about "
                   f"{skill / se:.1f} standard errors: weak but real evidence of skill")
    else:
        reading = (f"the calibrated score did not beat a coin flip {where} by more than one standard error "
                   f"({skill:+.4f} +/- {se:.4f}): no measurable skill, stated rather than hidden")
    bins: Dict[str, Dict[str, int]] = {}
    for s, y in pairs:
        bucket = f"{min(int(calibrated(s) * 5) * 20, 80)}-{min(int(calibrated(s) * 5) * 20 + 20, 100)}%"
        entry = bins.setdefault(bucket, {"n": 0, "hits": 0})
        entry["n"] += 1
        entry["hits"] += y
    reliability = [{"bucket": key, "n": v["n"], "observed_rate": round(v["hits"] / v["n"], 3)}
                   for key, v in sorted(bins.items())]
    platt.update(k=k, base_rate=round(base_rate, 4), oos_observations=m,
                 shrinkage_by_k={f"{key:.2f}": round(v, 4) for key, v in chosen["by_k"].items()} if chosen else None,
                 brier_in_sample=round(sum(errors_in) / n, 4) if n else None)
    return {"platt": platt, "base_rate": round(base_rate, 4), "shrinkage": k,
            "observations": n, "effective_sample": round(n * step / horizon, 1) if n else 0.0,
            "oos_observations": m,
            "brier": {"coin_flip_0_5": round(coin_mean, 4) if n else None,
                      "uncalibrated": round(sum(errors_raw) / n, 4) if n else None,
                      "calibrated": round(cal_mean, 4) if n else None,
                      "calibrated_in_sample": round(sum(errors_in) / n, 4) if n else None},
            "brier_standard_error": round(se, 4) if n else None,
            "skill_vs_coin_flip": round(skill, 4) if n else None,
            "reading": reading,
            "reliability_buckets": reliability,
            "method": (f"walk-forward over history available at the run date only: score computed at each date "
                       f"with data up to that date, outcome resolved {horizon} sessions later against the "
                       f"NIFTY 50, dates sampled every {step} sessions. The curve and the shrinkage toward the "
                       f"base rate are fitted on earlier dates whose outcomes had resolved, and scored on the "
                       f"date they did not see; the calibrated Brier is that out-of-sample figure.")}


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
    a, b, k, base = cal["platt"]["a"], cal["platt"]["b"], cal["shrinkage"], cal["base_rate"]
    tone, macro_sources = macro_tone(corpus, as_of)
    tilt = round(0.45 * tone, 4)
    cal["macro_tone"] = {"tone": round(tone, 4), "tilt_applied_to_every_score": tilt,
                         "sources": macro_sources,
                         "note": ("a market-wide shock moves every name's probability in the same "
                                  "direction; relative ranking is unchanged, the book de-risks")}
    records = []
    for code, s in sc.items():
        p = min(max(shrink(_sigmoid(a * (s + tilt) + b), base, k), FORECAST["min_prob"]), FORECAST["max_prob"])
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
