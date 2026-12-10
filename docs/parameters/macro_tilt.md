# macro_tilt

- **Setting:** `forecast.MACRO_TILT` in `conviction/forecast.py`
- **Value:** `0.45`
- **Where it acts:** `conviction/forecast.py`, `build_forecast`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Share of the macro tone applied to every company's score.

## Why this value

A market-wide event moves every name the same way. Under half weight, so a macro read does not drown out single-name evidence.
