# Limits

Every cap in Conviction: its value, the constant that holds it, the code that enforces it, why that value, and what
fails if someone changes it. The values below are checked against the code by `tests/test_docs.py`, so a cap cannot
change without this page changing. Where a cap has no test that exercises it, the last column says so.

## Portfolio risk caps

Held in `conviction/config.py`, `LIMITS`. Enforced in `conviction/portfolio.py`, function `build`. The paper book is
checked against all of them every run and the result is written to `outputs/portfolio.json` under `limit_checks`.

| Cap | Value | Constant | Why this value | What fails if it changes |
|---|---|---|---|---|
| Largest single name | 0.08 | `config.LIMITS["max_position"]` | No one thesis can dominate the book. | `test_docs` (value). `tests/test_pipeline.py::EndToEnd.test_portfolio_limits_hold` fails if the code lets a weight pass the cap. |
| Largest sector | 0.25 | `config.LIMITS["max_sector"]` | A sector shock should not arrive through several names at once. | `test_docs`; `test_portfolio_limits_hold` |
| Cash floor | 0.05 | `config.LIMITS["min_cash"]` | Some cash is always kept, so the book can be rebalanced. | `test_docs`; `test_portfolio_limits_hold` |
| Drawdown trigger | 0.10 | `config.LIMITS["max_drawdown"]` | Above a 10% estimated dip, every position is scaled by `risk_scale_on_breach` (0.60). | `test_docs`. No test forces a breach, so the scale-down branch is not exercised by a test. |
| Most names held | 10 | `config.LIMITS["max_names"]` | Keeps the book explainable line by line. | `test_docs`; `test_portfolio_limits_hold` |

The caps are enforced in this order inside `build`: pick the top names, scale to `gross_target`, clip each name to
`max_position`, scale each sector down to `max_sector`, scale everything down if cash would fall below `min_cash`, then check
the drawdown estimate. Positions under 0.5% are dropped before the cash check. The drawdown estimate is horizon volatility times 3.0, a stated heuristic set from the worst 20-session dip the book actually took.

## Evidence and cost caps

Held in `conviction/config.py`, `BUDGET`.

| Cap | Value | Constant | Enforced in | Why this value | What fails if it changes |
|---|---|---|---|---|---|
| Documents per company | 60 | `config.BUDGET["max_docs_per_company"]` | `conviction/pipeline.py`, `_admit_documents` | A big document set for one company cannot crowd out the others. News and macro are admitted before filings, so a deep filings window cannot drop every headline, and within each group the newest document is admitted first, so a name is scored on its recent filings rather than the oldest in the window. The dropped count is reported in `run_meta.json`. | `test_docs`; `tests/test_budget.py::test_document_cap_is_enforced_per_company` |
| Evidence cards per company | 24 | `config.BUDGET["max_evidence_cards"]` | `conviction/agents.py`, `ResearchAgent.run` | Bounds what the judge reads for one company. | `test_docs`. No behaviour test. |
| Token budget per run | 60,000 | `config.BUDGET["max_llm_tokens"]` | `conviction/pipeline.py`, `run`, via `TokenLedger.can_spend` | Bounds the cost of a run. When it is spent the run stops and names the company it stopped at. | `test_docs`; `tests/test_budget.py::test_token_budget_stops_the_run_and_says_where` and `::test_default_budget_is_not_exhausted_by_the_demo_run` |

## Input caps (what a stranger can send)

Held in `conviction/inputs.py`. Enforced there by `validate_item`, `check_body_size` and `check_feed_room`, which both
servers (`conviction/server.py`, `wsgi.py`) call, so the two cannot drift apart.

| Cap | Value | Constant | Why this value | What fails if it changes |
|---|---|---|---|---|
| Request body | 4,500,000 bytes | `inputs.MAX_BODY_BYTES` | Vercel's own request body cap. | `test_docs`. `tests/test_security.py::test_oversized_body_is_413` follows whatever the constant is, so it checks the rule, not the number. |
| Text of one feed item | 4,000 characters | `inputs.MAX_TEXT_CHARS` | Room for a real news item, small enough that a run stays fast. | `test_docs`; `test_text_over_the_limit_is_400` follows the constant. |
| Title | 300 characters | `inputs.MAX_TITLE_CHARS` | A headline. | `test_docs` only. |
| Source name | 120 characters | `inputs.MAX_SOURCE_CHARS` | A publisher name. | `test_docs` only. |
| Company code | 16 characters | `inputs.MAX_COMPANY_CHARS` | A ticker or an anonymised code. | `test_docs` only. |
| Feed items stored | 200 | `inputs.MAX_FEED_ITEMS` | Every run re-reads the whole feed, so it has to stay bounded. | `test_docs`; `tests/test_security.py::test_full_feed_is_400` also asserts the literal text "limit is 200". |

## Code size limits

Held at the top of `tests/test_limits.py`. They are set at what the code passes today, so they hold the line and do
not aspire to a tidier shape. Every run prints the measured maximum beside each limit
(`python3 -m unittest tests.test_limits -v`).

| Limit | Value | Constant | Why this value | What fails if it changes |
|---|---|---|---|---|
| Lines per file | 500 | `MAX_FILE_LINES` | Keeps modules readable. Measured maximum: 446 lines (`live.py`). | `test_docs`; `tests/test_limits.py::CodeLimits.test_file_length` fails if any module grows past it. |
| Lines per function | 94 | `MAX_FUNCTION_LINES` | Measured maximum: 94 lines (`cli.main`), so there is no headroom left. | `test_docs`; `::test_function_length` |
| Branches per function | 35 | `MAX_COMPLEXITY` | A McCabe-style count. Measured maximum: 34 (`portfolio.build`). | `test_docs`; `::test_function_complexity` |
| Arguments per function | 8 | `MAX_ARGUMENTS` | Measured maximum: 8 (`certify._run_attack`), so there is no headroom left; `forecast.walk_forward` takes 7. | `test_docs`; `::test_argument_count` |

These four limits sit inside a test file, so someone can raise them there. `test_docs` is what makes that visible: it
fails until this page says the same number.
