# Test report

Every figure below comes from a real run on 9 December 2026: Python 3.12.3, Linux, no network, no API key, from a clean checkout of this tree. Re-run it with the commands in the last section.

## Result

| Measure | Figure |
|---|---|
| Tests discovered and run | 184 |
| Failures, errors, skips | 0, 0, 0 |
| Wall time, plain run | 30.3 s (66.9 s before the shared certify baseline and the sentiment cache) |
| Wall time under coverage | 102.7 s |
| Line and branch coverage of `conviction/` and `wsgi.py` | 78% (3,137 statements, 643 missed; 978 branches) |
| ruff (E, F, I, B, UP, 100 columns) | 0 findings |
| mypy | 0 errors in 29 source files |

## What the 184 tests are

| File | Tests | What it checks |
|---|---|---|
| `tests/test_pipeline.py` | 32 | The whole desk on the stub: citations, verification refusals, forecast, portfolio limits, stress tests, run diff |
| `tests/test_certify.py` | 31 | Adversarial certification: attack library, the gate on what counts as an attack, certified number, sizing |
| `tests/test_security.py` | 29 | Response headers, CSP hash pin, 413/400/415/403/500 paths, escaping of hostile text, path handling, no eval, exec, pickle or subprocess |
| `tests/test_shock.py` | 21 | Handbook shocks, quarantine behaviour, model keys never seen by shock runs |
| `tests/test_accessibility.py` | 14 | Page structure: one h1, labelled controls, scoped table headers, focus, reduced motion, forced colors |
| `tests/test_cli.py` | 9 | `run`, `inspect`, `export`, `serve`, `add-feed-item` and their refusals |
| `tests/test_ui_plumbing.py` | 9 | Shock endpoint, cold-start serving of the committed run, static export |
| `tests/test_agentic.py`, `test_polarity.py`, `test_reasoning.py` | 7, 7, 7 | Model path with a fake provider and the reply cache, sentence polarity, the reasoning block |
| `tests/test_docs.py` | 5 | Numbers in the docs match the constants in code, and the test count quoted in the docs matches discovery |
| `tests/test_wsgi.py` | 5 | The hosted entry point answers the same routes |
| `tests/test_limits.py`, `test_budget.py`, `test_prompts_doc.py` | 4, 3, 1 | File, function and argument size caps; the token budget; PROMPTS.md equals the prompts the code sends |

## What is covered

Per-module line and branch coverage from the same run:

| Module | Cover | Module | Cover |
|---|---|---|---|
| `manipulation.py` | 96% | `forecast.py` | 92% |
| `shock.py` | 96% | `export.py` | 97% |
| `certify.py` | 96% | `pipeline.py` | 95% |
| `agents.py` | 94% | `cli.py` | 84% |
| `citations.py` | 84% | `wsgi.py` | 82% |
| `llm.py` | 82% | `portfolio.py` | 78% |

## What is not covered, and why

- `conviction/live.py` and `live_fetch.py`: 0%. They talk to Yahoo Finance and Google News, and the suite runs offline. The live path is exercised by hand, and a failed pull falls back to the stub loudly.
- `conviction/providers.py`: 53%, `llm_client.py`: 74%. The live HTTP call to a model provider is not made in tests; the fake provider covers parsing, caching, key rotation and refusal handling.
- `conviction/server.py`: 43%. Only the serving loop itself is untested; routes, limits and headers are in `wsgi.py` and covered there.
- `conviction/__main__.py`: 0%, a three-line entry point.
- Browser behaviour (drawer focus trap, the 15 s timeout and Retry button, layout at 390 px and 1280 px) was checked by hand in a real browser; the suite checks the markup, not the script.
- No load or concurrency test beyond the single lock around runs.
- The forecast has no measurable skill (Brier 0.2582 out of sample against 0.25 for a coin); the tests check that this is stated, not that it is better.

## Reproduce

```bash
python3 -m unittest discover -s tests                 # 184 tests, about 30 s
pip install ruff==0.17.6 mypy==2.4.1 coverage
ruff check . && mypy
coverage run --branch --source=conviction,wsgi -m unittest discover -s tests && coverage report
```
