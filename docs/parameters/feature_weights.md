# feature_weights

- **Setting:** `forecast.FEATURE_WEIGHTS` in `conviction/forecast.py`
- **Value:** `momentum_20 0.9, momentum_60 0.7, rel_strength_20 0.8, vol_60 -0.6, drawdown_120 0.3, volume_trend 0.2, sentiment 0.6`
- **Where it acts:** `conviction/forecast.py`, `scores`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

How much each standardised feature counts in the score before the probability is fitted.

## Why this value

Each feature is standardised across companies first, so none wins by having bigger units. Volatility is negative: a jumpier name scores lower.
