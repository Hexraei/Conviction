# unverified_reliability

- **Setting:** config.MANIPULATION["unverified_reliability"]
- **Value:** `0.35`
- **Where it acts:** `conviction/manipulation.py`, `screen`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_pipeline.py::Manipulation.test_planted_rumour_is_kept_out` and `tests/test_shock.py::HandbookShocks.test_fake_fraud_claim_is_blocked_as_a_rumour_and_moves_nothing`

## What it does

With the 0.3 margin in code, news or social text with rumour wording and reliability below 0.65 is blocked as evidence.

## Why this value

Rumour wording from a weak source is blocked until a filing or reliable report backs it. A reliable source using the same wording is not blocked.
