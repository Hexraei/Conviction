# max_sector

- **Setting:** config.LIMITS["max_sector"]
- **Value:** `0.25`
- **Where it acts:** `conviction/portfolio.py`, `build`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_pipeline.py::EndToEnd.test_portfolio_limits_hold` (fails if the book breaks the cap)

## What it does

Largest combined weight of one sector.

## Why this value

A sector-wide shock should not arrive through four names at once.
