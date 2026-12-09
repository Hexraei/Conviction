# stance_band

- **Setting:** literals 0.58 and 0.42 in `JudgeAgent.decide` and `build_forecast`
- **Value:** `constructive above 0.58, cautious below 0.42`
- **Where it acts:** `conviction/forecast.py`, `build_forecast`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Probability thresholds for the judge's stance.

## Why this value

A dead band between them, so the stance does not flip on a rounding difference.
