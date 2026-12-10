# stance_band

- **Setting:** `config.STANCE_CONSTRUCTIVE` and `config.STANCE_CAUTIOUS`
- **Value:** `constructive above 0.58, cautious below 0.42`
- **Where it acts:** `conviction/agents.py`, `JudgeAgent.decide`; the run report in `conviction/pipeline.py`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** no behaviour test; only the value is pinned

## What it does

Probability thresholds for the judge's stance.

## Why this value

A dead band between them, so the stance does not flip on a rounding difference.
