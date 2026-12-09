# hype_velocity_multiple

- **Setting:** config.MANIPULATION["hype_velocity_multiple"]
- **Value:** `3.0`
- **Where it acts:** `conviction/manipulation.py`, `screen`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

A company's daily mentions must reach this multiple of its own baseline to be flagged (flagged only, not blocked).

## Why this value

Judged against the company's own baseline, so a quiet name and a busy name are treated alike.
