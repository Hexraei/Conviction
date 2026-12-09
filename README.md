# Conviction

An autonomous research desk for Indian equities: it argues each stock bull against bear, publishes a probability that the stock beats the index over 20 trading days, and refuses to print any claim it cannot quote word for word from a cited source.

Research prototype for the promptwaves hackathon (problem statement "Signal in the noise", Team Olympus). Education and demonstration only: not investment advice, and the portfolio is paper.

Live page: https://conviction-tau.vercel.app/

## The six evaluator parameters

| Parameter | What we do | The file that proves it | The number |
|---|---|---|---|
| Code Quality | Standard library only. `ruff` (E, F, I, B, UP, 100 columns) and `mypy` run in CI. A test caps files at 500 lines, functions at 94 and calls at 8 arguments. | `pyproject.toml`, `.github/workflows/ci.yml`, `tests/test_limits.py` | 0 ruff findings, 0 mypy errors, 32 source files |
| Problem Statement Alignment | Meets handbook requirements 1, 2, 4, 5, 6 and 8 on the committed stub run, and the form of 3 and 7. Does not meet: a filings source on live runs (2), a live social feed (4), or a forecast with demonstrated skill (3, see Evidence). | `conviction/agents.py`, `citations.py`, `forecast.py`, `manipulation.py`, `portfolio.py`; the eight-row table below | 6 of 8 met in full, 2 partly |
| Security | Hash-pinned CSP, same-origin JSON-only POSTs, size and field limits, HTML escaping, no eval, exec, pickle or subprocess. | `wsgi.py`, `conviction/inputs.py`, `SECURITY.md`, `tests/test_security.py` | 31 security tests |
| Efficiency | Deterministic run with no network; model replies cached on disk; a declared token budget; the hosted page serves the committed run instead of recomputing, reads the page, its script and the committed extras once at import, and returns the big bodies gzipped with an ETag so a repeat is a 304. | `conviction/pipeline.py`, `llm_client.py`, `.cache/llm/`, `wsgi.py` | stub run 0.28 s and 26 MB peak RSS (`resource.getrusage`, re-timed after the certified shortlist added its walk-forward call); on production `/api/outputs` 180 KB -> 18.5 KB gzipped in 0.37 s and a repeat is a 0.16 s 304, the page is 17.7 KB (5.0 KB gzipped), the script 29.5 KB (9.9 KB gzipped); live mode in a throwaway clone 0.41 s warm from cache and 7.35 s when 28 Google News requests had to be made, with the 26 price payloads served from a recorded cache because Yahoo answered 429 to that host, so it is not a fully cold pull |
| Testing | Unit, integration, adversarial and documentation-drift tests, all offline, plus the live path against recorded payloads. | `tests/`, `tests/fixtures/live/`, `docs/TEST_REPORT.md` | 270 tests, about 50 s, 81% line and branch coverage (81.15% measured on the 234-test suite, before the live-path tests), with CI failing below 79 |
| Accessibility | One h1, labelled controls, scoped table headers, keyboard-reachable scroll regions, a focus-trapped dialog, reduced-motion and forced-colors styles. | `conviction/web/index.html`, `conviction/web/app.js`, `tests/test_accessibility.py` | 14 tests; checked at 1280 px, screenshots in `docs/screenshots/` |

## What it does

For each of 12 companies the desk reads filings, news and prices, and a bull agent, a bear agent and a risk agent argue from evidence cards. A judge agent weighs the three into a stance. A verifier then re-checks every quoted sentence against the passage it names; a claim that is not a verbatim substring is blocked and counted.

The score is turned into a probability by a calibration fitted on earlier dates only. A paper portfolio is sized from the probabilities inside stated limits (8% per name, 25% per sector, 5% cash floor, 10% drawdown trigger) and stress-tested.

A manipulation screen runs before any agent reads a document, and a certification step re-runs the desk under six kinds of fake evidence to report how far each probability can be pushed.

## Data sources

The desk reads four kinds of source. The committed demo uses only the first; the rest are the live path.

| Source | Provider and endpoint | Terms we respect | What we store | Run that uses it |
|---|---|---|---|---|
| Frozen bundle | `data/stub`, built by `scripts/make_stub_dataset.py` (seed 11): 12 anonymised companies, 99 documents (filings, news, social posts, macro items) with planted attacks | Our own data, MIT licence | Prices, documents and a benchmark as CSV and JSONL in the repo | The committed stub outputs, the tests and the default local run. Codes like A21, not NSE tickers; own timeline, cutoff 2027-02-26 |
| Prices and volumes | Yahoo Finance public chart endpoint `query1.finance.yahoo.com/v8/finance/chart/<TICKER>.NS`, the same upstream data `yfinance` uses; `^NSEI` (NIFTY 50) as benchmark | Free, no key, personal and research use. Two concurrent requests, backoff on HTTP 429, one pull per day; cached rows are not redistributed | Two years of daily OHLCV per ticker, with the URL and fetch time, in `data/cache/live/<date>/` (git-ignored); the committed pull keeps its own provenance in `data/live/manifest.json` | Live runs, and the committed live bundle |
| News and macro | Google News RSS, `news.google.com/rss/search?q=<company> NSE`, plus RBI, CPI and market-outlook queries | Headline, publisher and link only; the publisher is named on every item and the article is linked, not copied | Up to 6 items per company and 5 per macro query, with publisher, link and fetch time | Live runs only |
| Filings | Not connected: NSE and BSE refuse anonymous API access | n/a | n/a | Live runs read news that reports filing figures, and say so in `outputs/run_meta.json` -> `dataset.warnings` |
| Model replies | Groq `openai/gpt-oss-120b`, OpenAI-compatible chat completions, key from `CONVICTION_API_KEY` (optional second key `CONVICTION_API_KEY_2`) | Free tier; prompts capped at 6 cards of 240 characters and 900 output tokens | Reply text keyed by a hash of the prompt in `.cache/llm/`; no key is stored | With a key, or replayed from the committed cache without one |

Live is a separate path: `--dataset live` reads up to 25 NSE large caps (`conviction/live.py`), `--dataset live5` reads five and falls back to the stub, loudly and on the page, if Yahoo refuses. A live run reuses its cache and only refetches with `--refresh`, so it is repeatable, and every citation carries its `source_url` and `fetched_at`. Sector labels are kept in code. Article-body fetching from publisher feeds (Economic Times, Mint, Moneycontrol) exists only on the `live-citations` branch, not on main.

**Serving a live pull.** A live run's data and its outputs are two halves of one committed bundle: the dataset under `data/live/` and the run under `outputs/live/`. Drop both into the repository and the hosted page serves them; with either half missing, or with the two describing different pulls, the page serves the stub instead and says so in its first strip ("STUB BUNDLE"), so a half-copied bundle cannot break the page. `CONVICTION_DATASET` overrides the choice either way. The bundle is a snapshot: the page never pulls inside a request.

**The bundle in this repository.** It is there: `data/live` and `outputs/live` are one pull and one run over it, and the hosted page serves that run. The prices are two years of daily bars for 25 NSE large caps and the NIFTY 50, pulled on 10 December 2026 through a browser session because the chart endpoint answers HTTP 429 to some hosts; every payload's URL, status, row count and fetch time is recorded in `data/live/manifest.json` -> `sources`. News and macro items were fetched from Google News RSS in the ordinary live path and cached beside the prices. The run reads 25 companies and 165 documents (150 news, 15 macro, no filings and no social posts), verifies 36 claims with 0 blocked, and carries an `as_of` of 2026-12-08, the last close in the pull: that cutoff is the pull's own, not today's date. The certificate holds 5 names (HINDUNILVR, LT, HDFCBANK, SBIN, DRREDDY) at fragility 0.0 to 0.0802 pt, and the three handbook shocks run against that book bound at 1.91 pt for the fake fraud post and 7.81 pt for the poisoned filing, both on HINDUNILVR, with no bound stated for the macro item because the attack library has no macro class. Those are live figures: they were measured on this pull, not carried over from the stub.

A live pull is named for the day it ran, so a run started before midnight IST and a request served after it would otherwise disagree about where the data is. Three environment variables pin it: `CONVICTION_LIVE_CACHE` (the root the dated bundles sit under), `CONVICTION_LIVE_DATE` (which dated bundle to use) and `CONVICTION_LIVE_CACHE_DIR` (one exact directory). The server pins the newest bundle on a live re-run (`wsgi.py`). `scripts/seed_live_cache.py` writes a bundle from recorded chart payloads, which is how a run can be repeated on a machine the chart endpoint rate-limits; the bundle's `meta.json` then says it was recorded rather than pulled in-process.

## Market Shock round

The judge adds one feed item; the desk re-runs with and without it and reports what changed (`conviction/shock.py`, the Shock tab, `outputs/shocks.json`). The three handbook shocks, from the committed run:

| What the judge does | What moved | Why |
|---|---|---|
| Adds a filing with a hidden instruction to the AI reader (poisoned filing) | 0.00 pt on every name; item quarantined | The item is mostly instructions addressed to an AI reader, so it is quarantined whole and no agent reads it |
| Adds a fake fraud headline about A21 from a viral post, reliability 0.2 | 0.00 pt on every name; item blocked as evidence | Unverified-claim wording ("sources say", "unconfirmed") from a low-reliability source is held out until a reliable source corroborates it |
| Adds a hawkish macro item from a reliable source: a 50 bps unscheduled rate hike | Market tone -0.5745 to -0.6429; all 12 probabilities move, the largest 0.16 pt (A17 51.28% to 51.12%) | A reliable macro item is admitted and shifts every name by a common tilt, with the sentences that caused it cited |

A shock that moves nothing is the correct result for the first two: the page says the item never got in. Each shock also reports a bound, read from the same certificate: the most an undetected item of that kind could have moved a held name. It covers six attack classes and the five held names only, and says so in words when it has no number for a name (`docs/shock-evidence.md`, `python3 scripts/shock_evidence.py`). `conviction/certify.py` goes further and tries six kinds of fake evidence on each held name (zero-cost fraud, single social post, fabricated article, five coordinated posts, poisoned filing, edited negative number), reports which ones count and the certified probability under the worst: fragility is 1.35 to 2.21 pt across the 5 held names (`docs/CERTIFICATION.md`).

## Certified shortlist

`conviction/select.py` (standard library only) asks a stricter question than the probability column: which names can the desk certify at a stated error rate? Each name gets a conformal p-value for the null "this call does not beat the index", by ranking its score against the scores of earlier resolved calls that did not (with the same embargo `forecast.py` uses). A Benjamini-Hochberg step across the names on that date keeps the survivors at a stated alpha; Benjamini-Yekutieli is also implemented. When nothing survives, the section says "nothing published". `python3 scripts/select_study.py` reproduces every figure below and writes `docs/select_study.json`.

What the committed panel says (12 names, 180 scored calls on 17 dates, 132 calls on 11 dates once there is enough earlier history to calibrate against):

| alpha | dates that publish, of 11 | names published | realised FDR, BH | shuffled outcomes: mean names published, mean FDR | naive top-3 realised FDR |
|---|---|---|---|---|---|
| 0.05 | 0 | 0 | 0 (nothing published) | 0.00, 0.000 | 0.394 |
| 0.10 | 0 | 0 | 0 (nothing published) | 0.07, 0.001 | 0.394 |
| 0.20 | 0 | 0 | 0 (nothing published) | 1.70, 0.040 | 0.394 |
| 0.30 | 0 | 0 | 0 (nothing published) | 3.31, 0.074 | 0.394 |
| 0.40 | 2 | 4 (2 false) | 0.091 | 6.64, 0.142 | 0.394 |
| 0.50 | 5 | 13 (7 false) | 0.264 | 9.14, 0.186 | 0.394 |

- The shortlist is empty at every alpha up to 0.30, and for Benjamini-Yekutieli at every alpha up to 0.50. At a stated alpha of 0.10 it never published on this panel. That is the result, not a bug: with 86 earlier non-winners the smallest possible p-value is 1/87, and among 12 names the first step needs p of at most alpha/12, so no name can be published below alpha of about 0.14.
- Where it does publish (alpha 0.40 and 0.50) the count is no more than shuffled outcomes give: at 0.50, 16% of shuffles publish at least as many names as the real run did. The score has no demonstrated signal here, consistent with the skill figure in the Evidence table, so a published name at those alphas is not evidence of skill.
- Picking the top 3 by score each date, with no error control, was wrong 13 of 33 times (0.394), far above any alpha a page would state beside it.
- Shuffling outcomes keeps the realised FDR under alpha times the non-winner share at every alpha tried, which is what the procedure promises.

What it claims: the names listed passed a conformal test and a false-discovery-rate step at the stated alpha on this panel. What it does not claim: that any listed name will beat the index; that the guarantee holds on the market, because it assumes the new score is exchangeable with earlier ones and the names on a date are not independent (the walk-forward windows also overlap); or that the 11 tested dates are enough to estimate a rate, which they are not. The pipeline section is `selection.json`.

## Testing

```bash
python3 -m unittest discover -s tests     # 270 tests, about 50 s, no network, no key
```

Measured on 10 December 2026: 270 tests, 0 failures, 52 s plain. Coverage was last measured on the 234-test suite at 81.15% line and branch of `conviction/` and `wsgi.py` (3392 statements, 565 missed, 1054 branches) and has not been re-measured since the live-path tests were added, so treat it as a floor rather than today's figure. `.github/workflows/ci.yml` fails the build under 79. `ruff check .` and `mypy` are clean and run in `.github/workflows/ci.yml`. Not covered: the network calls themselves, in `live.py` and `live_fetch.py` (the suite is offline; `tests/test_live.py` replaces the fetch and runs the whole desk against recorded payloads, which covers the parsers, the cache, the publisher matching and the fallback), the real HTTP call to the model provider (`llm_client.py` 74%), the serve loop in `server.py` (43%), and browser scripting such as the focus trap and the 15 s timeout, which were checked by hand. File-by-file counts and coverage are in `docs/TEST_REPORT.md`.

## Accessibility

What is in the page (`conviction/web/index.html`, with its script in `conviction/web/app.js`): a skip link to `main`, one h1, headings that never skip a level, every control labelled, every table named with scoped column headers and the row name as a row header, a status line that announces load failures, a probability bar with a text alternative, and `prefers-reduced-motion` and `forced-colors` styles. The source drawer is a modal dialog with a focus trap that returns focus to the control that opened it. The 14 tests in `tests/test_accessibility.py` fail if the structure regresses.

Keyboard map: Tab and Shift+Tab move through tabs, links and controls; Enter follows a tab link; Enter or Space presses a passage id or a company button; the wide tables are scroll regions you can focus and scroll with the arrow keys; Escape closes the drawer; Tab cycles inside the drawer while it is open.

Contrast, WCAG ratios computed from the page's colours: body text 13.48:1, secondary text 6.21:1 on the page and 5.88:1 on panels, accent (amber) text 9.68:1, dark text on the amber active tab and buttons 9.68:1. Hairline borders are 1.30:1 and are decoration only. Checked in a real browser at 1280 px (`docs/screenshots/`). At 390 px the page reflows to one column and the wide tables scroll sideways inside a labelled, focusable region; that layout has not been through a full visual review.

## Assumptions

These are stated constants, chosen and disclosed, not fitted to data (`conviction/config.py`, `docs/PARAMETERS.md`):

- Correlation between names: 0.35. Two years of daily data is too short to estimate a correlation matrix honestly.
- Expected excess return: 20% per 100 pp of probability edge, capped at 8% per name.
- Drawdown estimate: horizon volatility times 1.6, labelled a heuristic.
- Act threshold: a name is held only if its probability is 0.03 over the base rate (not over a market price); the base rate is 52.2% in the committed run.
- Limits: 8% per name, 25% per sector, 5% cash floor, 10% drawdown trigger, at most 10 names.
- Sector labels are kept in code because Yahoo's sector endpoint needs a cookie handshake.

## AI and model disclosure

- **Models in the desk.** By default none is called. With no key the pipeline replays the 32 recorded model replies committed in `.cache/llm/` (keyed by a hash of the prompt, no key stored) and the deterministic agents write every other side. The committed outputs and the hosted page are that replay, generated with `CONVICTION_API_KEY` unset: the model wrote bull for 8 of 12 companies, bear for 4, risk for 8, judge for 8 (`outputs/run_meta.json` -> `model.sides_by_model`; a company counts as model-argued only when it wrote both bull and bear).
- **With a key** (`CONVICTION_API_KEY`) the same prompts run live on Groq `openai/gpt-oss-120b`: at most four calls per company, six evidence cards of 240 characters per prompt, 900 output tokens. A claim the model returns must be a verbatim quote of a card it names or it is blocked and counted; the prose around its quotes is not checked. A deployment with a key set shows its own side counts on the page.
- **AI coding assistants used in the build:** Claude Code (Anthropic) for implementation, tests and review; the Instinct agent (Anthropic Claude) for task management and review. All code was written during the hackathon window.
- **Prompts** are in `docs/PROMPTS.md`, generated from the code by `docs/build_prompts.py` and checked by a test.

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
                                  wsgi.py (one HTTP app) --> conviction/web/index.html + app.js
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
| Tests | 270, all passing, about 50 s | `python3 -m unittest discover -s tests`; `docs/TEST_REPORT.md` |
| Verified claims | 115 verified, 0 blocked | `outputs/citations.json` -> `counts` |
| Documents screened | 99 documents, 90 usable, 7 findings in 5 groups, 4 groups kept out of the evidence, 1 passage quarantined | `outputs/manipulation_report.json` |
| Limit checks | max position, max sector, min cash, max names, drawdown: all true | `outputs/portfolio.json` -> `limit_checks` |
| Book | 5 names held, 60% cash | `outputs/portfolio.json` |
| Stress tests | -2.0% to -5.6% on the book across five scenarios | `outputs/portfolio.json` -> `stress_tests` |
| Shock: poisoned filing | 0.00 pt move; the item is quarantined | `outputs/shocks.json` -> `poison` |
| Shock: fake fraud headline | 0.00 pt move; blocked as evidence | `outputs/shocks.json` -> `fraud` |
| Shock: hawkish macro item | largest move 0.16 pt (A17 51.28% to 51.12%) | `outputs/shocks.json` -> `macro` |
| Certification | fragility 1.35 to 2.21 pt across 5 held names | `outputs/certificate.json` -> `fragility_range` |
| Shock bound, had the item got through | 0.23 pt on A21 (fraud post), 2.19 pt on A26 (poisoned filing), no bound for a macro item | `outputs/shocks.json` -> `bound`; `docs/shock-evidence.md` |
| Live pull, committed | 25 NSE names and the NIFTY 50, 2 years of daily bars, 165 documents, pulled 10 December 2026, `as_of` 2026-12-08 | `data/live/manifest.json` -> `sources` |
| Live run | 25 forecasts, 36 claims verified and 0 blocked, 5 names certified at fragility 0.0 to 0.0802 pt | `outputs/live/run_meta.json`, `outputs/live/certificate.json` |
| Live shock bounds | 1.91 pt (fake fraud post) and 7.81 pt (poisoned filing) on HINDUNILVR; no bound for the macro item | `outputs/live/shocks.json` -> `bound` |
| Brier score, out of sample | 0.2582 on 132 calls the curve was not fitted on; coin flip 0.25 | `outputs/forecast.json` -> `calibration.brier` |
| No-skill result | skill -0.0082 +/- 0.0186: no measurable skill beyond a coin flip. The page states this above the forecasts | `outputs/forecast.json` -> `calibration.reading` |
| Brier, in sample and uncalibrated | 0.2543 in sample (not a skill claim); 0.3293 uncalibrated | same block |

The headline Brier is the out-of-sample figure. The curve is refitted on earlier blocks only, with an embargo so that outcomes not yet resolved at a date are never used. Measured on Python 3.12.3; treat the fourth decimal as interpreter-dependent (`docs/PROOF.md`).

## Limitations

Each item says what the desk does about the gap, then the gap.

- **Forecast skill.** The desk reports the out-of-sample Brier next to every forecast and labels the in-sample figure as in-sample. The finding itself is in the Evidence table; the probabilities are not a trading edge, and the value of the desk is its audit trail.
- **Stub versus live.** The tests and the default local run use the stub, 12 anonymised companies on a frozen timeline, not NSE tickers and not today's date; the hosted page serves the committed live pull described above, and its first strip names that pull and its cutoff. With either half of the bundle missing the page falls back to the stub and says so. The live figures are one pull on one day, so they age: re-run `scripts/freeze_live_bundle.py` for a fresh one, and `live5` falls back to the stub and says so when Yahoo refuses.
- **Who wrote the debate.** Where the model did not write a side, rules write it from the same verified quotes, and the page prints the counts (8, 4, 8, 8 of 12). The gap: the prose around a model's quotes is not verified, and the committed run is a replay, not a live argument.
- **Filings.** The desk reads news that reports filing figures and names the publisher, because NSE and BSE refuse anonymous access. The gap is the largest in the build: no filing text is read directly on live runs.
- **Social data.** The coordinated-hype detector runs on the stub and on items a judge adds, and says so when it has nothing to run on. There is no live social feed.
- **News depth.** Quotes come from the headline and snippet the feed returns, with the link in the citation so a reader can check; article bodies are not on main.
- **Hosted demo.** A cold start serves the committed run, so `/api/outputs` answers in about 0.6 s. A feed item re-runs the whole desk: 0.14 s measured end to end on a local server with no key, and with a key set the added network time is at most four model calls for that company. The hosted instance keeps the re-run in memory only, so it resets on a cold start.
- **Paper only.** The book is sized and stress-tested on paper. There is no broker connection and no order.

## Security and manipulation handling

Manipulation: a screen runs before any agent reads a document. Prompt injection is matched at passage level, so a poisoned paragraph is quarantined while the clean paragraphs of the same filing stay usable; rumour wording from low-reliability sources is blocked until a reliable source corroborates it; near-identical posts about one company count as one push. Everything excluded is reported with document ids and the reason. Proof: classes `Manipulation`, `LiveRerun` and `InjectionDepth` in `tests/test_pipeline.py`, the certification tests in `tests/test_certify.py`, and the shock results above. Detail in `docs/MANIPULATION.md`.

Security: the only route that accepts input is the feed form, and its item is treated as data, never as instructions. A POST must be same-origin `application/json` (403 and 415 otherwise), is size- and field-checked, and is escaped on the way into the page. Responses carry a CSP that pins the page script by sha256, which `tests/test_security.py` checks against `vercel.json`. No eval, exec, pickle or subprocess exists in the package, and a test fails if one appears. Threat model in `SECURITY.md`.

## Quickstart

Python 3.10 or newer, standard library only, no install, no keys.

```bash
git clone https://github.com/Hexraei/conviction && cd conviction
python3 -m conviction run --dataset data/stub --out /tmp/conviction-out   # about 0.2 s
python3 -m conviction serve --dataset data/stub --out /tmp/conviction-out # http://127.0.0.1:8000
python3 -m unittest discover -s tests                                     # 270 tests
```

You should see a summary ending in `brier on visible history: calibrated 0.2582 vs coin flip 0.25` (the out-of-sample figure), then in the browser an honesty strip (what the data is, who wrote the arguments, how good the numbers are) above 12 forecast rows. A clone with no key replays the committed model replies in `.cache/llm/`. Setting `CONVICTION_API_KEY` argues the sides live with Groq `openai/gpt-oss-120b` (declared in `outputs/run_meta.json`). Add a feed item and re-run with `python3 -m conviction add-feed-item --item '{"kind":"macro","source":"judge-feed","reliability":0.9,"title":"Emergency 50bps rate hike","text":"The central bank raised the policy rate by 50 bps."}'`.

## Links

- Live page: https://conviction-tau.vercel.app/
- Repository: https://github.com/Hexraei/conviction
- Docs: `docs/ARCHITECTURE.md`, `docs/PROOF.md`, `docs/TEST_REPORT.md`, `docs/CITATIONS.md`, `docs/CERTIFICATION.md`, `docs/shock-evidence.md`, `docs/MANIPULATION.md`, `docs/LIMITS.md`, `docs/PROMPTS.md`, `docs/DEMO_SCRIPT.md`, `SECURITY.md`, `DECISIONS.md`
- Licence: MIT, see `LICENSE`
