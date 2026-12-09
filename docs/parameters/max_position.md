# max_position

- **Setting:** config.LIMITS["max_position"]
- **Value:** `0.08`
- **Where it acts:** `conviction/portfolio.py`, `build`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_pipeline.py::EndToEnd.test_portfolio_limits_hold` (fails if the book breaks the cap)

## What it does

Largest weight any one name can hold in the paper book, as a fraction of the book.

## Why this value

No single name can hold more than 8% of the book, so one wrong thesis cannot dominate it. The portfolio code clips any larger weight down to this.
