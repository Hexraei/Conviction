# min_prob

- **Setting:** config.FORECAST["min_prob"]
- **Value:** `0.05`
- **Where it acts:** `conviction/forecast.py`, `build_forecast`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Lowest probability the desk will print.

## Why this value

The desk never claims certainty it cannot have.
