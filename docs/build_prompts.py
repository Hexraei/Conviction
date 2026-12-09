"""Regenerate docs/PROMPTS.md from the prompts the code actually sends.

    python3 docs/build_prompts.py

Run from the repo root. The doc is generated rather than hand-written so it cannot
drift from `conviction/llm.py`, which is the file that decides what a model is asked.
"""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from conviction import llm  # noqa: E402

TEMPLATE = """# Prompts: what the model is actually asked

Generated from `conviction/llm.py` by `python3 docs/build_prompts.py`, so this file
cannot drift from the code. Every prompt below is sent verbatim; nothing is added at
runtime except the evidence payload.

## The evidence payload (user message)

One JSON object per call:

```json
{{"company": "A21", "sector": "Industrials", "question": "<the role's task, below>",
 "price_context": {{"momentum_20": 0.03, "vol_60": 0.28, "...": "..."}},
 "evidence_cards": [{{"card_id": "...", "passage_id": "...", "date": "2026-06-30",
                     "source": "...", "reliability": 0.8, "quote": "<verbatim sentence>"}}],
 "debate_so_far": "<the other sides' prose, for the bear and the judge>"}}
```

At most 6 cards, each quote cut to 240 characters, so a call stays inside a free-tier
minute. The price context is measured from the dataset; it is not quoted, which is why
the risk agent may argue from it without a citation.

## The contract (system message)

```
{role_system}
```

## The four roles

The debate is a conversation, in this order: bull, then bear (handed the bull's case),
then risk (handed both), then the judge (handed all three).

### Bull

```
{bull}
```

### Bear

```
{bear}
```

### Risk

```
{risk}
```

### Judge

```
{judge}
```

## The gate

The model's prose is never evidence. A claim enters the record only when its `quote` is
a verbatim substring of the `quote` on the card it names, in the pack for that company.
Anything else is blocked, counted in `run_meta.json` under
`model.blocked_model_claims`, and the side falls back to the deterministic argument.
The strength, the probability and the stance band are computed by the desk; a model can
argue a case, it cannot move a number.

## Fallbacks, in the order they are tried

1. Model replies and verifies: the model's case is used.
2. Model replies but nothing verifies: the rules argue that side, and the block is counted.
3. Provider errors, rate-limits twice, or no key: rules argue every side of that company,
   and `model.mode` becomes `partial` or `rules-only` with a sentence saying why.
4. No rebuttal from the model: the desk sets the bear's own strongest evidence against the
   bull's, or says plainly that the bear found no counter, and the page names which.

## Why `max_tokens` is 900 and not 500

`openai/gpt-oss-120b` spends its thinking inside the completion budget. At 500 tokens a
bull call used 498 on reasoning and returned empty content with `finish_reason: length`.
900 finishes the same call with about 500 thinking tokens and about 1250 characters of
JSON. An empty reply with `finish_reason: length` is retried once at double the budget
before the desk falls back to rules.
"""


def build() -> str:
    return TEMPLATE.format(role_system=llm.ROLE_SYSTEM, bull=llm.ROLE_TASK["bull"],
                           bear=llm.ROLE_TASK["bear"], risk=llm.ROLE_TASK["risk"],
                           judge=llm.JUDGE_SYSTEM)


if __name__ == "__main__":
    path = os.path.join(HERE, "docs", "PROMPTS.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(build())
    print(f"wrote {path}")
