# risk_scale_on_breach

- **Setting:** config.LIMITS["risk_scale_on_breach"]
- **Value:** `0.6`
- **Where it acts:** `conviction/portfolio.py`, `build`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Fraction of every position that survives a drawdown breach.

## Why this value

Every position is multiplied by this when the drawdown limit is breached, which cuts the book by 40%. It is a stated choice, not a fitted one.
