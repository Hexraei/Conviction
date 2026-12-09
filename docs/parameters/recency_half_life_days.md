# recency_half_life_days

- **Setting:** config.EVIDENCE["recency_half_life_days"]
- **Value:** `120.0`
- **Where it acts:** `conviction/agents.py`, `ResearchAgent.run`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Days after which a passage counts half as much as a fresh one.

## Why this value

A filing from two quarters back still counts, at about half weight.
