# similarity_threshold

- **Setting:** config.MANIPULATION["similarity_threshold"]
- **Value:** `0.55`
- **Where it acts:** `conviction/manipulation.py`, `detect_coordinated_hype`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_pipeline.py::Manipulation.test_coordinated_hype_cluster_is_one_finding` and `::test_no_finding_is_a_false_positive_on_plain_chatter`

## What it does

How alike two posts' wording must be to count as the same push (Jaccard similarity of content words).

## Why this value

High enough that two people writing about the same filing in their own words do not trip it.
