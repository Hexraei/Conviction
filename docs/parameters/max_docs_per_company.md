# max_docs_per_company

- **Setting:** config.BUDGET["max_docs_per_company"]
- **Value:** `60`
- **Where it acts:** `conviction/pipeline.py`, `_admit_documents`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_budget.py::test_document_cap_is_enforced_per_company`

## What it does

Most documents admitted per company. The rest are dropped and counted in `run_meta.json`.

## Why this value

Same reason as `max_evidence_cards`, but sized for a twelve-month filings window: 60 is
enough for a full year of a large cap's material announcements plus its headlines, and a
run over the committed live bundle admits 1,505 documents in about ten seconds.
