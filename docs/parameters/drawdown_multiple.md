# drawdown_multiple

- **Setting:** `portfolio.DRAWDOWN_MULTIPLE` in `conviction/portfolio.py`
- **Value:** `3.0`
- **Where it acts:** `conviction/portfolio.py`, `_risk`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Estimated worst dip = horizon volatility times this number.

## Why this value

A labelled heuristic, not a model, and 1.6 was too small: on the committed live data the worst 20-session dip actually taken is 1.82 times what 1.6 estimates, 7.73% against 4.25%. At 3.0 the same book estimates 7.97% and its worst realised step is 7.73%, which is 2.91 times its horizon volatility of 2.66%, and 0 of the 13 steps went deeper. It is fitted on 13 overlapping windows of one history, so it is a floor rather than a forecast, and every run prints the realised dip beside it.
