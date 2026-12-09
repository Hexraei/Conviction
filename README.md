# Conviction

An autonomous research desk for Indian equities: it argues each stock bull against bear, publishes a probability that the stock beats the index over 20 trading days, and refuses to print any claim it cannot quote word for word from a cited source.

Research prototype for the promptwaves hackathon (problem statement "Signal in the noise", Team Olympus). Education and demonstration only: not investment advice, and the portfolio is paper.

Live page: https://conviction-tau.vercel.app/

## The six evaluator parameters

| Parameter | What we do | The file that proves it | The number |
|---|---|---|---|
| Code Quality | Standard library only. `ruff` (E, F, I, B, UP, 100 columns) and `mypy` run in CI. A test caps files at 500 lines, functions at 120 and calls at 8 arguments. | `pyproject.toml`, `.github/workflows/ci.yml`, `tests/test_limits.py` | 0 ruff findings, 0 mypy errors, 29 source files |
| Problem Statement Alignment | One probability per company with its event and resolution rule; every claim quoted from a source; planted rumours and injected instructions kept out of the evidence. | `conviction/forecast.py`, `citations.py`, `manipulation.py` | 12 forecasts, 115 verified claims, 0 blocked |
| Security | Hash-pinned CSP, same-origin JSON-only POSTs, size and field limits, HTML escaping, no eval, exec, pickle or subprocess. | `wsgi.py`, `conviction/inputs.py`, `SECURITY.md`, `tests/test_security.py` | 29 security tests |
| Efficiency | Deterministic run with no network; model replies cached on disk; a declared token budget; the hosted page serves the committed run instead of recomputing. | `conviction/pipeline.py`, `llm_client.py`, `.cache/llm/` | stub run 0.2 s; `/api/outputs` 0.5 to 0.7 s measured on production |
| Testing | Unit, integration, adversarial and documentation-drift tests, all offline. | `tests/`, `docs/TEST_REPORT.md` | 183 tests, about 30 s, 78% line and branch coverage |
| Accessibility | One h1, labelled controls, scoped table headers, keyboard-reachable scroll regions, a focus-trapped dialog, reduced-motion and forced-colors styles. | `conviction/web/index.html`, `tests/test_accessibility.py` | 14 tests; checked at 390 px and 1280 px, screenshots in `docs/screenshots/` |

## What it does

For each of 12 companies the desk reads filings, news and prices, and a bull agent, a bear agent and a risk agent argue from evidence cards. A judge agent weighs the three into a stance. A verifier then re-checks every quoted sentence against the passage it names; a claim that is not a verbatim substring is blocked and counted.

The score is turned into a probability by a calibration fitted on earlier dates only. A paper portfolio is sized from the probabilities inside stated limits (8% per name, 25% per sector, 5% cash floor, 10% drawdown trigger) and stress-tested.

A manipulation screen runs before any agent reads a document, and a certification step re-runs the desk under six kinds of fake evidence to report how far each probability can be pushed.

## Architecture

```
Yahoo Finance + Google News RSS --> live.py (cache, provenance) --+
data/stub (committed demo, tests) -> adapter.py ------------------+
                                                                  v
                                   manipulation.screen() --> corpus.py (passages, TF-IDF)
                                     |                             |
                       quarantined / blocked                 research agent
                       (reported, never read)                      | evidence cards
                                                                   v
                                    bull agent | bear agent | risk agent    (llm.py when a key or
                                                                   |         the reply cache is present)
                                          citations.verify()  <----+  verbatim check
                                                                   | verified or blocked
                                                             judge agent --> thesis
                                                                   |
                                          forecast.py (walk-forward Platt calibration)
                                                                   |
                                          portfolio.py (limits, five stress scenarios)
                                                                   |
                                          certify.py, shock.py (attacks and what-ifs)
                                                                   |
                           report.py, export.py --> outputs/*.json, site/index.html
                                                                   |
                                  wsgi.py (one HTTP app) --> conviction/web/index.html
```

## The eight handbook requirements

| # | Requirement | Where | How to check it |
|---|---|---|---|
| 1 | Multi-agent desk: research, 3+ debating agents, a judge | `conviction/agents.py` | `outputs/thesis.md` shows bull, bear and risk arguments and the judge's stance per name |
| 2 | Every claim cited; unsourced claims blocked | `conviction/citations.py` | `outputs/citations.json`: `counts` is 115 verified, 0 blocked, with `source_url` and character spans |
| 3 | Committed forecast with explicit probabilities and reasoning | `conviction/forecast.py` | `outputs/forecast.json`: `probability`, `event`, `resolution`, `drivers`, `calibration` |
| 4 | Manipulation resistance | `conviction/manipulation.py` | `outputs/manipulation_report.json`; tests `Manipulation`, `LiveRerun`, `InjectionDepth` in `tests/test_pipeline.py` |
| 5 | Paper portfolio inside limits, stress-tested | `conviction/portfolio.py` | `outputs/portfolio.json`: `limit_checks`, `stress_tests` |
| 6 | Plain language, risk disclosures, education not advice | `conviction/explain.py` | `outputs/explain.md`, and the "Plain English" tab |
| 7 | Engineering: design, cost | `docs/ARCHITECTURE.md`, `conviction/providers.py`, `llm_client.py` | token ledger in `outputs/run_meta.json`; at most 4 model calls per company |
| 8 | Judges add a feed item and re-run live | `wsgi.py`, `conviction/cli.py` | the form on the page, or `python3 -m conviction add-feed-item` (see `docs/DEMO_SCRIPT.md`) |

## Evidence

Each row is a committed output or a command you can run.

| Claim | Number | Where to read it |
|---|---|---|
| Tests | 183, all passing, about 30 s | `python3 -m unittest discover -s tests`; `docs/TEST_REPORT.md` |
| Verified claims | 115 verified, 0 blocked | `outputs/citations.json` -> `counts` |
| Documents screened | 99 documents, 90 usable, 7 findings in 5 groups, 4 groups kept out of the evidence, 1 passage quarantined | `outputs/manipulation_report.json` |
| Limit checks | max position, max sector, min cash, max names, drawdown: all true | `outputs/portfolio.json` -> `limit_checks` |
| Book | 5 names held, 60% cash | `outputs/portfolio.json` |
| Stress tests | -2.0% to -5.6% on the book across five scenarios | `outputs/portfolio.json` -> `stress_tests` |
| Shock: poisoned filing | 0.00 pt move; the item is quarantined | `outputs/shocks.json` -> `poison` |
| Shock: fake fraud headline | 0.00 pt move; blocked as evidence | `outputs/shocks.json` -> `fraud` |
| Shock: hawkish macro item | largest move 0.16 pt (A17 51.28% to 51.12%) | `outputs/shocks.json` -> `macro` |
| Certification | fragility 1.35 to 2.21 pt across 5 held names | `outputs/certificate.json` -> `fragility_range` |
| Brier score, out of sample | 0.2582 on 132 calls the curve was not fitted on; coin flip 0.25 | `outputs/forecast.json` -> `calibration.brier` |
| No-skill result | skill -0.0082 +/- 0.0186: no measurable skill beyond a coin flip | `outputs/forecast.json` -> `calibration.reading` |
| Brier, in sample and uncalibrated | 0.2543 in sample (not a skill claim); 0.3293 uncalibrated | same block |

The headline Brier is the out-of-sample figure. The curve is refitted on earlier blocks only, with an embargo so that outcomes not yet resolved at a date are never used. Measured on Python 3.12.3; treat the fourth decimal as interpreter-dependent (`docs/PROOF.md`).

## Limitations

- **No measurable forecasting skill.** On this history the calibrated score does not beat a coin flip by more than one standard error. The page states this above the forecasts. The desk's value here is the audit trail and the refusal to print unsupported claims, not the probabilities.
- **The committed demo is not live data.** `data/stub` is 12 anonymised companies with codes like A21, not NSE tickers, and its own frozen timeline (cutoff 2027-02-26, not today's date). The live adapter (`--dataset live` for up to 25 NSE large caps, `live5` for five) is a separate path; when Yahoo refuses it, `live5` falls back to the stub and says so on the page. The committed outputs and the hosted page are the stub run.
- **The model wrote only part of the debate.** In the committed run it wrote bull for 6 of 12 companies, bear for 3, risk for 6 and the judge for 6 (`outputs/run_meta.json` -> `model.sides_by_model`); the committed run is a replay of cached replies, generated with no key set. Fixed rules wrote every other side from the same verified quotes. A claim the model returns must be a verbatim quote of a card; the prose around its quotes is not checked.
- **No filings source.** NSE and BSE refuse anonymous API access, so live runs read news that reports filing figures. No social feed, so the coordinated-hype detector only runs on the stub and on items a judge adds.
- **News is headline and snippet**, plus article paragraphs only where a publisher feed gives a direct link.
- **Stated constants, not fitted:** correlation 0.35, 20% excess return per 100 pp of probability edge, drawdown estimate of 1.6 times horizon volatility.
- **The hosted demo shows the committed run.** Custom shocks and feed re-runs execute the whole desk and are slow there. A cold start does not recompute.
- **Paper only.** No broker connection, no orders.

## Security and manipulation handling

Manipulation: a screen runs before any agent reads a document. Prompt injection is matched at passage level, so a poisoned paragraph is quarantined while the clean paragraphs of the same filing stay usable; rumour wording from low-reliability sources is blocked until a reliable source corroborates it; near-identical posts about one company count as one push. Everything excluded is reported with document ids and the reason. Proof: classes `Manipulation`, `LiveRerun` and `InjectionDepth` in `tests/test_pipeline.py`, the certification tests in `tests/test_certify.py`, and the shock results above. Detail in `docs/MANIPULATION.md`.

Security: the only route that accepts input is the feed form, and its item is treated as data, never as instructions. A POST must be same-origin `application/json` (403 and 415 otherwise), is size- and field-checked, and is escaped on the way into the page. Responses carry a CSP that pins the page script by sha256, which `tests/test_security.py` checks against `vercel.json`. No eval, exec, pickle or subprocess exists in the package, and a test fails if one appears. Threat model in `SECURITY.md`.

## Quickstart

Python 3.10 or newer, standard library only, no install, no keys.

```bash
git clone https://github.com/Hexraei/conviction && cd conviction
python3 -m conviction run --dataset data/stub --out /tmp/conviction-out   # about 0.2 s
python3 -m conviction serve --dataset data/stub --out /tmp/conviction-out # http://127.0.0.1:8000
python3 -m unittest discover -s tests                                     # 183 tests
```

You should see a summary ending in `brier on visible history: calibrated 0.2582 vs coin flip 0.25` (the out-of-sample figure), then in the browser an honesty strip (data is the stub, who wrote the arguments, "NO MEASURABLE SKILL") above 12 forecast rows. A clone with no key replays the committed model replies in `.cache/llm/`. Setting `CONVICTION_API_KEY` argues the sides live with Groq `openai/gpt-oss-120b` (declared in `outputs/run_meta.json`). Add a feed item and re-run with `python3 -m conviction add-feed-item --item '{"kind":"macro","source":"judge-feed","reliability":0.9,"title":"Emergency 50bps rate hike","text":"The central bank raised the policy rate by 50 bps."}'`.

AI assistants used in the build, as the rules require: Claude Code (Anthropic) and the Instinct agent (Anthropic Claude), for scaffolding, review and documentation.

## Links

- Live page: https://conviction-tau.vercel.app/
- Repository: https://github.com/Hexraei/conviction
- Docs: `docs/ARCHITECTURE.md`, `docs/PROOF.md`, `docs/TEST_REPORT.md`, `docs/CITATIONS.md`, `docs/CERTIFICATION.md`, `docs/MANIPULATION.md`, `docs/LIMITS.md`, `docs/PROMPTS.md`, `docs/DEMO_SCRIPT.md`, `SECURITY.md`, `DECISIONS.md`
- Licence: MIT, see `LICENSE`
