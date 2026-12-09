# min_cash

- **Setting:** config.LIMITS["min_cash"]
- **Value:** `0.05`
- **Where it acts:** `conviction/portfolio.py`, `build`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_pipeline.py::EndToEnd.test_portfolio_limits_hold` (fails if the book breaks the cap)

## What it does

Smallest share of the book kept as cash.

## Why this value

A paper book with no cash cannot be rebalanced, so some is always held back.
