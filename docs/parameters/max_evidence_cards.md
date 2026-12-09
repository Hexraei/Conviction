# max_evidence_cards

- **Setting:** config.BUDGET["max_evidence_cards"]
- **Value:** `24`
- **Where it acts:** `conviction/agents.py`, `ResearchAgent.run`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Most evidence cards one company can produce.

## Why this value

A wordy document set cannot crowd out the rest of the book.
