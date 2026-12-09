# max_llm_tokens

- **Setting:** config.BUDGET["max_llm_tokens"]
- **Value:** `60000`
- **Where it acts:** `conviction/pipeline.py`, `run` (checked with `TokenLedger.can_spend`)
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_budget.py::test_token_budget_stops_the_run_and_says_where` and `::test_default_budget_is_not_exhausted_by_the_demo_run`

## What it does

Token budget for a run. When it is spent the run stops and reports the company it stopped at.

## Why this value

Bounds the cost of a run even with the optional model providers on.
