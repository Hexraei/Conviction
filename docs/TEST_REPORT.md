# Test report

The test counts and wall time below were measured on this tree on 10 December 2026, Linux, no network, no API key. The coverage figures are older: they were measured on the 234-test suite and have not been re-measured since the live-path tests were added, so they are a floor, not today's number. Re-run it all with the commands in the last section.

## Result

| Measure | Figure |
|---|---|


| Tests discovered and run | 453 |
| Failures, errors, skips | 0, 0, 0 |
| Wall time, plain run | 87.2 s |
| Line and branch coverage of `conviction/` and `wsgi.py` | 81.15% (3392 statements, 565 missed; 1054 branches), measured on the 234-test suite before the live-path tests were added and not re-measured since. CI fails under 79 |
| ruff (E, F, I, B, UP, 100 columns) | 0 findings, from the CI run on this tree |
| mypy | 0 errors, from the CI run on this tree |

## What is covered

Per-module line and branch coverage from the 234-test coverage run, every module in `conviction/` plus `wsgi.py` (the modules split out of larger ones, `adapter_files`, `bound`, `certify_render`, `live_fetch`, `pipeline_support` and `shock_render`, are included):

| Module | Statements | Cover |
|---|---|---|
| `__init__.py` | 1 | 100% |
| `__main__.py` | 3 | 0% |
| `adapter.py` | 230 | 84% |
| `adapter_files.py` | 54 | 81% |
| `agents.py` | 216 | 94% |
| `bound.py` | 45 | 94% |
| `certify.py` | 179 | 96% |
| `certify_render.py` | 15 | 95% |
| `citations.py` | 91 | 84% |
| `cli.py` | 121 | 84% |
| `config.py` | 10 | 100% |
| `corpus.py` | 146 | 87% |
| `explain.py` | 50 | 95% |
| `export.py` | 87 | 97% |
| `forecast.py` | 205 | 92% |
| `inputs.py` | 69 | 90% |
| `live.py` | 201 | 0% |
| `live_fetch.py` | 123 | 47% |
| `llm.py` | 150 | 81% |
| `llm_client.py` | 213 | 74% |
| `manipulation.py` | 150 | 97% |
| `pipeline.py` | 169 | 96% |
| `pipeline_support.py` | 119 | 76% |
| `portfolio.py` | 105 | 82% |
| `providers.py` | 16 | 100% |
| `report.py` | 21 | 96% |
| `select.py` | 115 | 95% |
| `server.py` | 26 | 43% |
| `shock.py` | 185 | 99% |
| `shock_render.py` | 23 | 78% |
| `wsgi.py` | 254 | 83% |

## What is not covered, and why

- `conviction/live.py`: 0%, and `live_fetch.py`: 47%. They talk to Yahoo Finance and Google News, and the suite runs offline; what is covered in `live_fetch.py` is the 2 MB read cap and the DOCTYPE and ENTITY refusals, which never touch the network. The live path is exercised by hand, and a failed pull falls back to the stub loudly.
- `conviction/llm_client.py`: 74%. The live HTTP call to the model provider is not made in tests; the fake provider covers parsing, caching, key rotation and refusal handling.
- `conviction/server.py`: 43%. Only the serving loop itself is untested; routes, limits and headers are in `wsgi.py` and covered there.
- `conviction/__main__.py`: 0%, a three-line entry point.
- Browser behaviour (drawer focus trap, the 15 s timeout and Retry button, layout at 394 px and 1280 px) was checked by hand in a real browser; the suite checks the markup, not the script.
- No load or concurrency test beyond the single lock around runs.
- The forecast has no measurable skill (Brier 0.2582 out of sample against 0.25 for a coin); the tests check that this is stated, not that it is better.

## Reproduce

```bash


python3 -m unittest discover -s tests                 # 453 tests, about 82 s
pip install ruff==0.17.6 mypy==2.4.1 coverage
ruff check . && mypy
coverage run --branch --source=conviction,wsgi -m unittest discover -s tests && coverage report
```
