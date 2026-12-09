# max_passage_chars

- **Setting:** config.EVIDENCE["max_passage_chars"]
- **Value:** `1400`
- **Where it acts:** `conviction/corpus.py`, `chunk_document`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Intended passage size. **Not wired in yet:** `chunk_document` has its own default of 1400 and nothing reads this setting, so changing it does nothing today.

## Why this value

Long enough for a sentence with its qualifiers, short enough that a quote can be checked by eye.
