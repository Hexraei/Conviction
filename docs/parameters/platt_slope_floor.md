# platt_slope_floor

- **Setting:** literal 0.2 in `fit_platt` (also the grid minimum)
- **Value:** `0.2`
- **Where it acts:** `conviction/forecast.py`, `fit_platt`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Smallest slope the calibration can pick.

## Why this value

Without a floor, a score with no measurable skill collapses every name to 50% and the desk says nothing. The Brier numbers show what the floor costs.
