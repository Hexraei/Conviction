# max_drawdown

- **Setting:** config.LIMITS["max_drawdown"]
- **Value:** `0.1`
- **Where it acts:** `conviction/portfolio.py`, `build`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

If the estimated worst dip over the horizon is above this, every position is scaled down by `risk_scale_on_breach`.

## Why this value

A 10% estimated dip is where we stop calling the book low-risk. The estimate is a heuristic (horizon volatility times 3.0), not a fitted model.
