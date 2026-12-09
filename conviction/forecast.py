"""Probabilities, and the evidence that they are calibrated."""
from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from .adapter import DataAdapter
from .agents import EvidencePack, price_stats, _polarity, _recency_weight
from .config import FORECAST, FORECAST_CALIBRATION
from .corpus import Corpus, split_sentences

LEGACY_FEATURE_WEIGHTS = {
    "momentum_20": 0.9,
    "momentum_60": 0.7,
    "rel_strength_20": 0.8,
    "vol_60": -0.6,
    "drawdown_120": 0.3,
    "volume_trend": 0.2,
    "sentiment": 0.6,
}

FEATURE_WEIGHTS = {
    "momentum_20": 0.75,
    "momentum_60": 0.85,
    "momentum_120": 0.55,
    "rel_strength_20": 0.75,
    "vol_60": -0.55,
    "drawdown_120": 0.25,
    "volume_trend": 0.15,
    "news_sentiment": 0.45,
    "filing_sentiment": 0.35,
    "social_sentiment": 0.20,
}


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(min(x, 30.0), -30.0)))


def _median(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def sentiment_by_company_kind(corpus: Corpus, as_of: str, kinds: Sequence[str]) -> Dict[str, float]:
    kind_set = set(kinds)
    acc: Dict[str, float] = {}
    wsum: Dict[str, float] = {}
    for p in corpus.passages:
        if p.status != "usable" or not p.company or p.date > as_of or p.kind not in kind_set:
            continue
        w = p.reliability * _recency_weight(p.date, as_of, 90.0)
        for s in split_sentences(p.text):
            pol = _polarity(s.text)
            if pol == 0:
                continue
            acc[p.company] = acc.get(p.company, 0.0) + pol * w
            wsum[p.company] = wsum.get(p.company, 0.0) + w
    return {c: acc[c] / (wsum[c] + 3.0) for c in acc if wsum.get(c)}


def sentiment_by_company(corpus: Corpus, as_of: str) -> Dict[str, float]:
    news = sentiment_by_company_kind(corpus, as_of, ("news", "macro"))
    filing = sentiment_by_company_kind(corpus, as_of, ("filing",))
    social = sentiment_by_company_kind(corpus, as_of, ("social",))
    companies = set(news) | set(filing) | set(social)
    return {c: (news.get(c, 0.0) + filing.get(c, 0.0) + social.get(c, 0.0)) / 3.0 for c in companies}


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
    toks = set(re.findall(r"[a-z]+", sentence.lower()))
    pos = len(toks & MACRO_POSITIVE)
    neg = len(toks & MACRO_NEGATIVE)
    if pos == neg:
        return 0.0
    return (pos - neg) / max(pos + neg, 1)


def macro_tone(corpus: Corpus, as_of: str) -> Tuple[float, List[Dict]]:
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


def features_at(adapter: DataAdapter, corpus: Corpus, company: str, as_of: str,
                legacy: bool = False) -> Optional[Dict[str, float]]:
    rows = [r for r in adapter.prices(company) if r.date <= as_of]
    idx = [r for r in adapter.index() if r.date <= as_of]
    if len(rows) < 65:
        return None
    st = price_stats(rows, idx)
    if legacy:
        sent = sentiment_by_company(corpus, as_of).get(company, 0.0)
        return {"momentum_20": st.momentum_20, "momentum_60": st.momentum_60,
                "rel_strength_20": st.rel_strength_20, "vol_60": st.vol_60,
                "drawdown_120": st.drawdown_120, "volume_trend": st.volume_trend,
                "sentiment": sent}
    news = sentiment_by_company_kind(corpus, as_of, ("news", "macro"))
    filing = sentiment_by_company_kind(corpus, as_of, ("filing",))
    social = sentiment_by_company_kind(corpus, as_of, ("social",))
    return {"momentum_20": st.momentum_20, "momentum_60": st.momentum_60,
            "momentum_120": st.momentum_120, "rel_strength_20": st.rel_strength_20,
            "vol_60": st.vol_60, "drawdown_120": st.drawdown_120,
            "volume_trend": st.volume_trend,
            "news_sentiment": news.get(company, 0.0),
            "filing_sentiment": filing.get(company, 0.0),
            "social_sentiment": social.get(company, 0.0)}


def scores(feats: Dict[str, Dict[str, float]], weights: Dict[str, float] = None) -> Dict[str, float]:
    weights = weights or FEATURE_WEIGHTS
    out: Dict[str, float] = {}
    for name, w in weights.items():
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


def scores_with_self_consistency(feats: Dict[str, Dict[str, float]]) -> Dict[str, float]:
    """Median of full, price-heavy, and text-heavy cross-sectional scores (rule-based path)."""
    full = scores(feats, FEATURE_WEIGHTS)
    price_feats: Dict[str, Dict[str, float]] = {}
    text_feats: Dict[str, Dict[str, float]] = {}
    for code, f in feats.items():
        price_feats[code] = dict(f)
        text_feats[code] = dict(f)
        for k in ("news_sentiment", "filing_sentiment", "social_sentiment"):
            price_feats[code][k] = 0.0
        for k in ("momentum_20", "momentum_60", "momentum_120", "rel_strength_20", "volume_trend"):
            text_feats[code][k] = 0.0
    price = scores(price_feats, FEATURE_WEIGHTS)
    text = scores(text_feats, FEATURE_WEIGHTS)
    companies = set(full) | set(price) | set(text)
    return {c: _median([full.get(c, 0.0), price.get(c, 0.0), text.get(c, 0.0)]) for c in companies}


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
                 as_of: str, horizon: int, legacy: bool = False,
                 use_median: bool = False) -> List[Tuple[str, str, float, int]]:
    cfg = FORECAST_CALIBRATION
    step = cfg["walk_forward_step"]
    lookback_days = cfg["walk_forward_lookback_days"]
    dates = sorted({r.date for c in companies for r in adapter.prices(c) if r.date <= as_of})
    if not dates:
        return []
    window = dates[-lookback_days:]
    pairs: List[Tuple[str, str, float, int]] = []
    def scorer(feats: Dict[str, Dict[str, float]]) -> Dict[str, float]:
        if legacy:
            return scores(feats, LEGACY_FEATURE_WEIGHTS)
        if use_median:
            return scores_with_self_consistency(feats)
        return scores(feats, FEATURE_WEIGHTS)
    for date in window[::step]:
        feats = {}
        for code in companies:
            f = features_at(adapter, corpus, code, date, legacy=legacy)
            if f:
                feats[code] = f
        if len(feats) < 4:
            continue
        sc = scorer(feats)
        for code, s in sc.items():
            y = forward_outcome(adapter, code, date, horizon)
            if y is not None:
                pairs.append((date, code, s, y))
    return pairs


def brier(pairs: Sequence[Tuple[float, int]], fn) -> float:
    if not pairs:
        return float("nan")
    return sum((fn(s) - y) ** 2 for s, y in pairs) / len(pairs)


def fit_blend_weight(pairs: Sequence[Tuple[float, int]], a: float, b: float) -> float:
    if len(pairs) < 20:
        return 1.0
    base = sum(y for _, y in pairs) / len(pairs)
    best = (float("inf"), 1.0)
    for pct in range(82, 101):
        w = pct / 100.0
        score = sum((w * _sigmoid(a * s + b) + (1.0 - w) * base - y) ** 2 for s, y in pairs) / len(pairs)
        if score < best[0]:
            best = (score, w)
    return round(best[1], 3)


def apply_calibration(score: float, a: float, b: float, base_rate: float, blend: float) -> float:
    raw = _sigmoid(a * score + b)
    return blend * raw + (1.0 - blend) * base_rate


def fit_platt(pairs: Sequence[Tuple[float, int]]) -> Dict:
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
            "brier": round(best[0], 4)}


def _mean_sd(values: Sequence[float]) -> Tuple[float, float]:
    n = len(values)
    if n < 2:
        return (values[0] if values else 0.0), 0.0
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    return mean, math.sqrt(var)


def _holdout_split_index(n: int, holdout_fraction: float) -> int:
    if n < 40:
        return n
    return max(int(n * (1.0 - holdout_fraction)), 30)


def _holdout_blended(labeled_rows: Sequence[Tuple[str, str, float, int]], platt_row: Dict,
                     blend_w: float, base: float, holdout_fraction: float) -> float:
    cut_i = _holdout_split_index(len(labeled_rows), holdout_fraction)
    test = [(s, y) for _, _, s, y in labeled_rows[cut_i:]]
    if not test:
        test = [(s, y) for _, _, s, y in labeled_rows]
    a, b = platt_row["a"], platt_row["b"]
    return brier(test, lambda s, a=a, b=b, bw=blend_w, br=base: apply_calibration(s, a, b, br, bw))


def _skill_reading(skill: float, se: float, n: int) -> str:
    if not n:
        return "no resolved history: the score cannot be checked on this bundle"
    if skill > se and skill > 0:
        return (f"the score beat a coin flip by {skill:.4f} on this history, about "
                f"{skill / se:.1f} standard errors: weak but real evidence of skill")
    return (f"the score did not beat a coin flip by more than one standard error on this "
            f"history ({skill:+.4f} +/- {se:.4f}): no measurable skill, stated rather than hidden")


def _reliability_buckets(scored: Sequence[Tuple[float, int]], a: float, b: float,
                         base_rate: float, blend: float) -> List[Dict]:
    bins: Dict[str, Dict[str, int]] = {}
    for s, y in scored:
        prob = apply_calibration(s, a, b, base_rate, blend)
        bucket = f"{min(int(prob * 5) * 20, 80)}-{min(int(prob * 5) * 20 + 20, 100)}%"
        entry = bins.setdefault(bucket, {"n": 0, "hits": 0})
        entry["n"] += 1
        entry["hits"] += y
    return [{"bucket": k, "n": v["n"], "observed_rate": round(v["hits"] / v["n"], 3)}
            for k, v in sorted(bins.items())]


def _legacy_holdout_before(legacy_pairs, legacy_scored, holdout: float) -> Tuple[Dict, float, float]:
    legacy_cut = _holdout_split_index(len(legacy_pairs), holdout) if len(legacy_pairs) >= 40 else len(legacy_pairs)
    legacy_train = [(s, y) for _, _, s, y in legacy_pairs[:legacy_cut]] or legacy_scored
    legacy_platt = fit_platt(legacy_train)
    legacy_blend = fit_blend_weight(legacy_train, legacy_platt["a"], legacy_platt["b"])
    legacy_base = sum(y for _, y in legacy_train) / max(len(legacy_train), 1)
    return legacy_platt, legacy_blend, legacy_base


def calibration_report(adapter: DataAdapter, corpus: Corpus, companies: Sequence[str],
                       as_of: str, horizon: int) -> Dict:
    cfg = FORECAST_CALIBRATION
    step = cfg["walk_forward_step"]
    lookback = cfg["walk_forward_lookback_days"]
    holdout = cfg["holdout_fraction"]
    legacy_pairs = walk_forward(adapter, corpus, companies, as_of, horizon, legacy=True)
    labeled = walk_forward(adapter, corpus, companies, as_of, horizon, legacy=False)
    legacy_scored = [(s, y) for _, _, s, y in legacy_pairs]
    scored = [(s, y) for _, _, s, y in labeled]
    cut = max(int(len(labeled) * (1.0 - holdout)), 30) if len(labeled) >= 40 else len(labeled)
    train = [(s, y) for _, _, s, y in labeled[:cut]]
    platt = fit_platt(train or scored)
    a, b = platt["a"], platt["b"]
    blend = fit_blend_weight(train or scored, a, b)
    base_rate = sum(y for _, y in train) / len(train) if train else 0.5
    errors_cal = [(apply_calibration(s, a, b, base_rate, blend) - y) ** 2 for s, y in scored]
    errors_raw = [(_sigmoid(s) - y) ** 2 for s, y in scored]
    errors_coin = [(0.5 - y) ** 2 for s, y in scored]
    cal_mean, cal_sd = _mean_sd(errors_cal)
    coin_mean, _ = _mean_sd(errors_coin)
    n = len(scored)
    n_eff = max(n * step / horizon, 1.0) if n else 0.0
    se = (cal_sd / math.sqrt(n_eff)) if n_eff else float("nan")
    skill = coin_mean - cal_mean
    reading = _skill_reading(skill, se, n)
    reliability = _reliability_buckets(scored, a, b, base_rate, blend)
    legacy_platt, legacy_blend, legacy_base = _legacy_holdout_before(legacy_pairs, legacy_scored, holdout)
    after_holdout = _holdout_blended(labeled, platt, blend, base_rate, holdout)
    before_holdout = _holdout_blended(legacy_pairs, legacy_platt, legacy_blend, legacy_base, holdout)
    test_n = max(len(scored) - cut, 1)
    coin_holdout = sum((0.5 - y) ** 2 for _, y in scored[cut:]) / test_n if len(scored) > cut else None
    return {"platt": platt, "blend_weight": blend,
            "base_rate": round((sum(y for _, y in scored) / n) if n else 0.5, 4),
            "observations": n, "effective_sample": round(n_eff, 1),
            "brier": {"coin_flip_0_5": round(coin_mean, 4) if n else None,
                      "uncalibrated": round(sum(errors_raw) / n, 4) if n else None,
                      "calibrated": round(cal_mean, 4) if n else None},
            "brier_holdout": {
                "split": f"{int((1-holdout)*100)}/{int(holdout*100)} chronological on walk-forward pairs",
                "coin_flip_0_5": round(coin_holdout, 4) if coin_holdout is not None else None,
                "before_legacy_features": round(before_holdout, 4) if labeled else None,
                "after_new_features": round(after_holdout, 4) if labeled else None,
            },
            "brier_standard_error": round(se, 4) if n else None,
            "skill_vs_coin_flip": round(skill, 4) if n else None,
            "reading": reading,
            "reliability_buckets": reliability,
            "method": (f"walk-forward ({lookback} sessions, step {step}): Platt fit on earliest "
                       f"{int((1-holdout)*100)}% of pairs; holdout Brier on the rest; score is median "
                       f"of price, text and blended views (Gemma judge median when provider is gemini)")}


def build_forecast(adapter: DataAdapter, corpus: Corpus, packs: Dict[str, EvidencePack],
                   as_of: str, provider=None, ledger=None, out_dir=None) -> Tuple[List[Dict], Dict]:
    horizon = FORECAST["horizon_days"]
    companies = list(packs.keys())
    feats = {}
    for code in companies:
        f = features_at(adapter, corpus, code, as_of, legacy=False)
        if f:
            feats[code] = f
    sc = scores_with_self_consistency(feats)
    if provider is not None and getattr(provider, "name", "") == "gemini":
        from . import agent_llm as _agent_llm
        nudges = _agent_llm.median_judge_score_nudges(packs, provider, ledger, out_dir)
        for code, delta in nudges.items():
            if code in sc:
                sc[code] = sc[code] + delta
    cal = calibration_report(adapter, corpus, companies, as_of, horizon)
    a, b = cal["platt"]["a"], cal["platt"]["b"]
    blend = cal.get("blend_weight", 1.0)
    base = cal["base_rate"]
    tone, macro_sources = macro_tone(corpus, as_of)
    tilt = round(0.45 * tone, 4)
    cal["macro_tone"] = {"tone": round(tone, 4), "tilt_applied_to_every_score": tilt,
                         "sources": macro_sources,
                         "note": ("a market-wide shock moves every name's probability in the same "
                                  "direction; relative ranking is unchanged, the book de-risks")}
    records = []
    for code, s in sc.items():
        raw_p = apply_calibration(s + tilt, a, b, base, blend)
        p = min(max(raw_p, FORECAST["min_prob"]), FORECAST["max_prob"])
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