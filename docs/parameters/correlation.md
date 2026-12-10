# correlation

- **Setting:** `portfolio.CORRELATION` in `conviction/portfolio.py`
- **Value:** `0.35`
- **Where it acts:** `conviction/portfolio.py`, `_risk`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Assumed correlation between any two names, used for the volatility and drawdown estimate.

## Why this value

A stated assumption, not an estimate: 300 sessions cannot support a fitted 12 by 12 matrix without false precision. It is set high on purpose, so the worst-dip estimate is larger than independence would give.
