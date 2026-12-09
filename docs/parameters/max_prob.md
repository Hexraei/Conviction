# max_prob

- **Setting:** config.FORECAST["max_prob"]
- **Value:** `0.95`
- **Where it acts:** `conviction/forecast.py`, `build_forecast`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Highest probability the desk will print.

## Why this value

Same reason as `min_prob`, from the other side.
