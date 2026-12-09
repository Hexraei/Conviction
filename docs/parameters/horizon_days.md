# horizon_days

- **Setting:** config.FORECAST["horizon_days"]
- **Value:** `20`
- **Where it acts:** `conviction/forecast.py`, `build_forecast` and `calibration_report`; also read by `pipeline.run` and `explain.py`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

How many trading days ahead each probability looks.

## Why this value

About four weeks: long enough for a thesis to play out, short enough to tie the outcome to it. Note: the drawdown estimate in `portfolio.build` writes `20/252` directly, so it does not follow this setting.
