# min_position_weight

- **Setting:** `portfolio.MIN_POSITION_WEIGHT` in `conviction/portfolio.py`
- **Value:** `0.005`
- **Where it acts:** `conviction/portfolio.py`, `_sized`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Positions below this weight are dropped.

## Why this value

Half a percent is noise, not a holding.
