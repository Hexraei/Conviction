# min_edge_to_act

- **Setting:** config.FORECAST["min_edge_to_act"]
- **Value:** `0.03`
- **Where it acts:** `conviction/portfolio.py`, `build`; also read in `conviction/pipeline.py`, `run`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

How far above the base rate a probability must be before the name can be held.

## Why this value

Below 3 points the signal is inside the noise, so the book stays in cash instead of acting on it.
