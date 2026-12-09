# top_k

- **Setting:** config.EVIDENCE["top_k"]
- **Value:** `6`
- **Where it acts:** `conviction/agents.py`, `ResearchAgent.run`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

With the six research questions, sets a soft stop at `top_k` x 6 = 36 cards per company: once a company has that many, the current passage stops adding sentences. `max_evidence_cards` then trims to the 24 strongest.

## Why this value

Limits how much one company can influence the judge. In practice `max_evidence_cards` (24) is the tighter limit.
