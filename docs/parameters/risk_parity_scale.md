# risk_parity_scale

- **Setting:** `portfolio.RISK_PARITY_SCALE` in `conviction/portfolio.py`
- **Value:** `0.3`
- **Where it acts:** `conviction/portfolio.py`, `_candidates`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Position size is the edge times 0.30 divided by the name's volatility.

## Why this value

Bigger edge means a bigger position and higher volatility means a smaller one. Only the ratios matter, because weights are rescaled to `gross_target` afterwards.
