# walk_forward_step

- **Setting:** default `step=10` in `walk_forward` and `calibration_report`
- **Value:** `10`
- **Where it acts:** `conviction/forecast.py`, `walk_forward`, `calibration_report`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Sessions between the dates used to test calibration.

## Why this value

20-day outcomes overlap, so the effective sample is scaled by step over horizon, so the standard error is not overstated.
