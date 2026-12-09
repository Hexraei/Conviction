# max_names

- **Setting:** config.LIMITS["max_names"]
- **Value:** `10`
- **Where it acts:** `conviction/portfolio.py`, `build`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_pipeline.py::EndToEnd.test_portfolio_limits_hold` (fails if the book breaks the cap)

## What it does

Most positions the book can hold.

## Why this value

Keeps the book small enough to explain line by line.
