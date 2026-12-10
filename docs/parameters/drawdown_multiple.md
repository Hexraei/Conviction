# drawdown_multiple

- **Setting:** `portfolio.DRAWDOWN_MULTIPLE` in `conviction/portfolio.py`
- **Value:** `3.0`
- **Where it acts:** `conviction/portfolio.py`, `_risk`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Estimated worst dip = horizon volatility times this number.

## Why this value

A labelled heuristic, not a model, and 1.6 was too small: on the committed live data the worst 20-session dip actually taken was 1.85 times what 1.6 estimates. At 3.0 the same book estimates 8.61% against a worst step of 8.49%. It is fitted on 13 overlapping windows of one history, so it is a floor rather than a forecast, and every run prints the realised dip beside it.
