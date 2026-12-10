# drawdown_multiple

- **Setting:** `portfolio.DRAWDOWN_MULTIPLE` in `conviction/portfolio.py`
- **Value:** `3.0`
- **Where it acts:** `conviction/portfolio.py`, `_risk`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Estimated worst dip = horizon volatility times this number.

## Why this value

A labelled heuristic, not a model, and 1.6 was too small: on the committed live data the worst 20-session dip actually taken was 1.58 times the estimate. The ratio measured 2.53 on the ten-name book and 2.94 on the eight-name book the exit rule leaves, so 3.0 covers both. It is fitted on 13 overlapping windows of one history, so it is a floor rather than a forecast, and every run prints the realised dip beside it.
