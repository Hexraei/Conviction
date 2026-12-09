# per_query

- **Setting:** config.EVIDENCE["per_query"]
- **Value:** `3`
- **Where it acts:** `conviction/agents.py`, `ResearchAgent.run`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Passages retrieved for each of the six research questions.

## Why this value

Three passages per question is enough to find the sentence that answers it, without padding the pack with near-duplicates.
