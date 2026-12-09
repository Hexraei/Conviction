# coordination_min_accounts

- **Setting:** config.MANIPULATION["coordination_min_accounts"]
- **Value:** `3`
- **Where it acts:** `conviction/manipulation.py`, `detect_coordinated_hype`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_pipeline.py::Manipulation.test_coordinated_hype_cluster_is_one_finding`

## What it does

Fewest distinct accounts that make a cluster.

## Why this value

Two accounts agreeing is a conversation. Three or more in a window is a pattern.
