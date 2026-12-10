# drawdown_multiple

- **Setting:** `portfolio.DRAWDOWN_MULTIPLE` in `conviction/portfolio.py`
- **Value:** `1.6`
- **Where it acts:** `conviction/portfolio.py`, `_risk`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Estimated worst dip = horizon volatility times this number.

## Why this value

A labelled heuristic, not a model. It is output as an estimate, never as a prediction.
