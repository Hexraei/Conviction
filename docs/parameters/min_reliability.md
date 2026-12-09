# min_reliability

- **Setting:** config.EVIDENCE["min_reliability"]
- **Value:** `0.5`
- **Where it acts:** `conviction/agents.py`, `ResearchAgent.run`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Lowest source reliability that can support a claim.

## Why this value

A source below half reliability cannot become evidence, even if it is the only one on the topic.
