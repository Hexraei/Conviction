# coordination_window_hours

- **Setting:** config.MANIPULATION["coordination_window_hours"]
- **Value:** `8`
- **Where it acts:** `conviction/manipulation.py`, `detect_coordinated_hype`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_pipeline.py::Manipulation.test_coordinated_hype_cluster_is_one_finding` (the stub burst fits in the window)

## What it does

Time window in which near-identical posts count as one push.

## Why this value

Posts further apart than this are treated as separate opinions, not one push.
