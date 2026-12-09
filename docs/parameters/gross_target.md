# gross_target

- **Setting:** config.LIMITS["gross_target"]
- **Value:** `0.85`
- **Where it acts:** `conviction/portfolio.py`, `build`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Invested share of the book before the caps cut it down.

## Why this value

Position sizes are scaled so they add up to this share before the per-name and per-sector caps are applied. The caps can only lower it, so the book is often invested well below 85% (38.4% in the stub run).
