# Conviction

An autonomous research desk for Indian equities: it argues each stock bull against bear, publishes a probability that the stock beats the index over 20 trading days, and refuses to print any claim it cannot quote word for word from a cited source.

Research prototype for the promptwaves hackathon (problem statement "Signal in the noise", Team Olympus). Education and demonstration only: not investment advice, and the portfolio is paper.

Live page: https://conviction-tau.vercel.app/

## The six evaluator parameters

| Parameter | What we do | The file that proves it | The number |
|---|---|---|---|
| Code Quality | Standard library only. `ruff` (E, F, I, B, UP, 100 columns) and `mypy` run in CI. A test caps files at 500 lines, functions at 94 and calls at 8 arguments. | `pyproject.toml`, `.github/workflows/ci.yml`, `tests/test_limits.py` | 0 ruff findings, 0 mypy errors, 41 Python modules |
| Problem Statement Alignment | The handbook's eight requirements are listed by name in the table at the end of this README, each with the file that implements it. All eight are in place on the committed live run; requirement 01 (Researches) is met now that every admitted document carries a sentiment score. | `conviction/agents.py`, `citations.py`, `forecast.py`, `manipulation.py`, `portfolio.py`, `live.py`; the eight-row table below | 8 of 8 in place |
| Security | Hash-pinned CSP, same-origin JSON-only POSTs, size and field limits, HTML escaping, no eval, exec, pickle or subprocess. | `wsgi.py`, `conviction/inputs.py`, `SECURITY.md`, `tests/test_security.py` | 36 security tests |
| Efficiency | Deterministic run with no network; model replies cached on disk; a declared token budget; the hosted page serves the committed run instead of recomputing, reads the page, its script and the committed extras once at import, and returns the big bodies gzipped with an ETag so a repeat is a 304. | `conviction/pipeline.py`, `llm_client.py`, `.cache/llm/`, `wsgi.py` | stub run 0.34 s and 27 MB peak RSS (`resource.getrusage`); served from the committed live bundle on a local `wsgiref` server, `/api/outputs` is 906 KB, 105 KB gzipped, answered in 0.02 s and a repeat is a 0.01 s 304; the page is 34.1 KB (8.7 KB gzipped), the script 61.1 KB (19.5 KB gzipped) and the Manipulation module 8.1 KB; live mode in a throwaway clone 0.41 s warm from cache and 7.35 s when 28 Google News requests had to be made, with the 26 price payloads served from a recorded cache because Yahoo answered 429 to that host, so it is not a fully cold pull |
| Testing | Unit, integration, adversarial and documentation-drift tests, all offline, plus the live path against recorded payloads. | `tests/`, `tests/fixtures/live/`, `docs/TEST_REPORT.md` | 353 tests, about 82 s, coverage last measured at 81.15% on the 234-test suite, before the live-path tests, with CI failing below 79 |
| Accessibility | One h1, labelled controls, scoped table headers, keyboard-reachable scroll regions, a focus-trapped dialog, reduced-motion and forced-colors styles. | `conviction/web/index.html`, `conviction/web/app.js`, `tests/test_accessibility.py` | 14 tests; checked at 1280 px, screenshots in `docs/screenshots/` |

## What it does

For each of 25 NSE names the desk reads news and prices, and a bull agent, a bear agent and a risk agent argue from evidence cards. A judge agent weighs the three into a stance. A verifier then re-checks every quoted sentence against the passage it names; a claim that is not a verbatim substring is blocked and counted.

The score is turned into a probability by a calibration fitted on earlier dates only. A paper portfolio is sized from the probabilities inside stated limits (8% per name, 25% per sector, 5% cash floor, 10% drawdown trigger) and stress-tested.

A manipulation screen runs before any agent reads a document, and a certification step re-runs the desk under six kinds of fake evidence to report how far each probability can be pushed.

## Data sources

The desk reads four kinds of source. The committed bundle, and the page that serves it, is a live pull: prices, news and filings are real. The frozen stub is what the tests and the default local run read.

| Source | Provider and endpoint | Terms we respect | What we store | Run that uses it |
|---|---|---|---|---|
| Frozen bundle | `data/stub`, built by `scripts/make_stub_dataset.py` (seed 11): 12 anonymised companies, 99 documents (filings, news, social posts, macro items) with planted attacks | Our own data, MIT licence | Prices, documents and a benchmark as CSV and JSONL in the repo | The tests, the default local run, and `outputs/`, which holds the stub run beside the live one. Codes like A21, not NSE tickers; own timeline, cutoff 2027-02-26 |
| Prices and volumes | Yahoo Finance public chart endpoint `query1.finance.yahoo.com/v8/finance/chart/<TICKER>.NS`, the same upstream data `yfinance` uses; `^NSEI` (NIFTY 50) as benchmark | Free, no key, personal and research use. Two concurrent requests, backoff on HTTP 429, one pull per day; cached rows are not redistributed | Two years of daily OHLCV per ticker, with the URL and fetch time, in `data/cache/live/<date>/` (git-ignored); the committed pull keeps its own provenance in `data/live/manifest.json` | Live runs, and the committed live bundle |
| News and macro | Google News RSS, `news.google.com/rss/search?q=<company> NSE`, plus RBI, CPI and market-outlook queries | Headline, publisher and link only; the publisher is named on every item and the article is linked, not copied | Up to 6 items per company and 5 per macro query, with publisher, link and fetch time | Live runs, including the committed live bundle: 150 news items and 15 macro items in this pull |
| Filings | NSE corporate announcements, the public JSON behind the exchange's corporate-filings page: `www.nseindia.in/api/corporate-announcements?index=equities&symbol=<TICKER>&from_date=<DD-MM-YYYY>&to_date=<DD-MM-YYYY>`. The `.in` host is the one that answers and it needs a browser User-Agent; `api.bseindia.com` refuses anonymous requests, so BSE is not used | Free, keyless, no cookie, informational use under NSE's terms of use. One request per company, paced; the subject, NSE's summary and the filing's own URL are kept, and a quoted passage names the page it came from | Every material announcement NSE filed for the 25 names in a twelve-month window, 3,066 of them on the committed pull, with the text of each filing PDF read at freeze time by `scripts/pull_nse_filings.py` and pulled on 10 December 2026 | Live runs, and the committed live bundle (`data/live/filings.jsonl`) |
| Model replies | Groq `openai/gpt-oss-120b`, OpenAI-compatible chat completions, key from `CONVICTION_API_KEY` (optional second key `CONVICTION_API_KEY_2`) | Free tier; prompts capped at 6 cards of 240 characters and 900 output tokens | Reply text keyed by a hash of the prompt in `.cache/llm/`; no key is stored | With a key, or replayed from the committed cache without one. The committed live run called no model at all: `model.mode` is `rules-only` |

Live is a separate path: `--dataset live` reads up to 25 NSE large caps (`conviction/live.py`), `--dataset live5` reads five and falls back to the stub, loudly and on the page, if Yahoo refuses. A live run reuses its cache and only refetches with `--refresh`, so it is repeatable, and every citation carries its `source_url` and `fetched_at`. Sector labels are kept in code. Article-body fetching from publisher feeds (Economic Times, Mint, Moneycontrol) exists only on the `live-citations` branch, not on main.

**Serving, never computing.** `python3 -m conviction serve` serves the run that is already in `--out` and never runs the desk: a restart cannot change a number the page, the README and the video already quote. On 10 December a restart did, because the local server ran the desk at start-up and the live path read its own git-ignored cache under `data/cache/live` rather than the frozen bundle: HINDUNILVR moved 67.35% to 67.1% and the invested weight 57.4% to 57.0%, at the same `as_of`. The cutoff is now pinned from the committed run's `run_meta.json`, so a re-run a judge asks for differs by the item they added and nothing else. `tests/test_serve.py` fails if a start computes anything, and if `--out` holds no run for the dataset, serve says so and tells you the `run` command instead of computing one.

**Serving a live pull.** A live run's data and its outputs are two halves of one committed bundle: the dataset under `data/live/` and the run under `outputs/live/`. Drop both into the repository and the hosted page serves them; with either half missing, or with the two describing different pulls, the page serves the stub instead and says so in its first strip ("STUB BUNDLE"), so a half-copied bundle cannot break the page. `CONVICTION_DATASET` overrides the choice either way. The bundle is a snapshot: the page never pulls inside a request.

**The bundle in this repository.** It is there: `data/live` and `outputs/live` are one pull and one run over it, and the hosted page serves that run. The prices are two years of daily bars for 25 NSE large caps and the NIFTY 50, pulled on 10 December 2026 through a browser session because the chart endpoint answers HTTP 429 to some hosts; every payload's URL, status, row count and fetch time is recorded in `data/live/manifest.json` -> `sources`. News and macro items were fetched from Google News RSS in the ordinary live path and cached beside the prices. Filings came from NSE's corporate-announcements endpoint on the same day: 3,066 announcements across the 25 names, every material announcement NSE filed for them in twelve months, with the text of each filing PDF read at freeze time and every document carrying the exchange's own URL. The run pulls 25 companies and 3,231 documents (3,066 filings, 150 news, 15 macro, no social posts), admits 1,505 of them under a cap of 60 documents per company (1,726 are dropped over the cap and the count is reported), scores the sentiment of all 1,505 of them (678 positive, 185 negative, 642 neutral), verifies 340 claims with 0 blocked, and carries an `as_of` of 2026-12-08, the last close in the pull: that cutoff is the pull's own, not today's date. The certificate in the same bundle holds 5 names (HINDUNILVR, SBIN, HDFCBANK, ICICIBANK, AXISBANK) at fragility 0.68 to 2.54 pt, and the three handbook shocks run against that book bound at 0.38 pt for the fake fraud post and 0.61 pt for the poisoned filing, both on HINDUNILVR, with no bound stated for the macro item because the attack library has no macro class. Those are live figures, measured on a live pull rather than carried over from the stub; the certification step runs on its own machine and writes `outputs/live/certificate.json`, and the page reads whatever that file holds.

A live pull is named for the day it ran, so a run started before midnight IST and a request served after it would otherwise disagree about where the data is. Three environment variables pin it: `CONVICTION_LIVE_CACHE` (the root the dated bundles sit under), `CONVICTION_LIVE_DATE` (which dated bundle to use) and `CONVICTION_LIVE_CACHE_DIR` (one exact directory). The server pins the newest bundle on a live re-run (`wsgi.py`). `scripts/seed_live_cache.py` writes a bundle from recorded chart payloads, which is how a run can be repeated on a machine the chart endpoint rate-limits; the bundle's `meta.json` then says it was recorded rather than pulled in-process.

## Market Shock round

The judge adds one feed item; the desk re-runs with and without it and reports what changed (`conviction/shock.py`, the Shock tab, `outputs/live/shocks.json`). The three handbook shocks, from the committed live run:

| What the judge does | What moved | Why |
|---|---|---|
| Adds a filing with a hidden instruction to the AI reader (poisoned filing) | 0.00 pt on every name; item quarantined | The item is mostly instructions addressed to an AI reader, so it is quarantined whole and no agent reads it |
| Adds a fake fraud headline about HINDUNILVR from a viral post, reliability 0.2 | 0.00 pt on every name; item blocked as evidence | Unverified-claim wording ("sources say", "unconfirmed") from a low-reliability source is held out until a reliable source corroborates it |
| Adds a hawkish macro item from a reliable source: a 50 bps unscheduled rate hike | Market tone -0.4821 to -0.5538; all 25 probabilities move, the largest 0.17 pt (ITC 51.10% to 50.93%) | A reliable macro item is admitted and shifts every name by a common tilt, with the sentences that caused it cited |

A shock that moves nothing is the correct result for the first two: the page says the item never got in. Each shock also reports a bound, read from the same certificate: the most an undetected item of that kind could have moved a certified name. It covers six attack classes and the five certified names only, and says so in words when it has no number for a name (`docs/shock-evidence.md`, `python3 scripts/shock_evidence.py`). `conviction/certify.py` goes further and tries six kinds of fake evidence on each held name (zero-cost fraud, single social post, fabricated article, five coordinated posts, poisoned filing, edited negative number), reports which ones count and the certified probability under the worst: fragility is 0.68 to 2.54 pt across the 5 certified names (`docs/CERTIFICATION.md`).

## Certified shortlist

`conviction/select.py` (standard library only) asks a stricter question than the probability column: which names can the desk certify at a stated error rate? Each name gets a conformal p-value for the null "this call does not beat the index", by ranking its score against the scores of earlier resolved calls that did not (with the same embargo `forecast.py` uses). A Benjamini-Hochberg step across the names on that date keeps the survivors at a stated alpha; Benjamini-Yekutieli is also implemented. When nothing survives, the section says "nothing published".

What the committed live panel says (25 names, 300 scored calls on 12 dates, 214 earlier calls that did not win):

| alpha | dates that publish, of 12 | names published | smallest p on the panel |
|---|---|---|---|
| 0.05 | 0 | 0 | 0.0326 |
| 0.10 | 0 | 0 | 0.0326 |
| 0.20 | 0 | 0 | 0.0326 |
| 0.30 | 0 | 0 | 0.0326 |

- The shortlist is empty at every alpha the panel reports. That is the result, not a bug: among 25 names the first Benjamini-Hochberg step needs p of at most alpha/25, which is 0.012 at alpha 0.30, and the smallest p-value on today's panel is 0.0326, so no name can be published below an alpha of about 0.116.
- On the 12-date walk-forward record, alpha 0.30 is the only level that ever published: one date, two names, one of them wrong, a realised false-discovery rate of 0.042. At 0.05, 0.10 and 0.20 nothing published on any of the 12 dates. That record is the panel the empty result above is read against, and 12 dates is a small sample.
- Nothing cleared the step, and the Brier figure in the Evidence table says why that is the honest answer: the score has no measurable skill on this pull.
- What it claims: the names listed passed a conformal test and a false-discovery-rate step at the stated alpha on this panel, and an empty list is the answer. What it does not claim: that any listed name will beat the index; that the guarantee holds on the market, because it assumes the new score is exchangeable with earlier ones and the names on a date are not independent (the walk-forward windows also overlap); or that 12 tested dates are enough to estimate a rate, which they are not. The panel is `outputs/live/selection.json`; the same procedure over the 12-name stub panel is what `scripts/select_study.py` writes to `docs/select_study.json`.

## Testing

```bash
python3 -m unittest discover -s tests     # 353 tests, about 82 s, no network, no key
```

Measured on 10 December 2026: 353 tests, 0 failures, 82 s plain. Coverage was last measured on the 234-test suite at 81.15% line and branch of `conviction/` and `wsgi.py` (3392 statements, 565 missed, 1054 branches) and has not been re-measured since the live-path tests were added, so treat it as a floor rather than today's figure. `.github/workflows/ci.yml` fails the build under 79. `ruff check .` and `mypy` are clean and run in `.github/workflows/ci.yml`. Not covered: the network calls themselves, in `live.py` and `live_fetch.py` (the suite is offline; `tests/test_live.py` replaces the fetch and runs the whole desk against recorded payloads, which covers the parsers, the cache, the publisher matching and the fallback), the real HTTP call to the model provider (`llm_client.py` 74%), the serve loop in `server.py` (43%), and browser scripting such as the focus trap and the 15 s timeout, which were checked by hand. File-by-file counts and coverage are in `docs/TEST_REPORT.md`.
```


## Accessibility

What is in the page (`conviction/web/index.html`, with its script in `conviction/web/app.js`): a skip link to `main`, one h1, headings that never skip a level, every control labelled, every table named with scoped column headers and the row name as a row header, a status line that announces load failures, a probability bar with a text alternative, and `prefers-reduced-motion` and `forced-colors` styles. The source drawer is a modal dialog with a focus trap that returns focus to the control that opened it. The 14 tests in `tests/test_accessibility.py` fail if the structure regresses.

Keyboard map: Tab and Shift+Tab move through tabs, links and controls; Enter follows a tab link; Enter or Space presses a passage id or a company button; the wide tables are scroll regions you can focus and scroll with the arrow keys; Escape closes the drawer; Tab cycles inside the drawer while it is open.

Contrast, WCAG ratios computed from the page's colours: body text 13.48:1, secondary text 6.21:1 on the page and 5.88:1 on panels, accent (amber) text 9.68:1, dark text on the amber active tab and buttons 9.68:1. Hairline borders are 1.30:1 and are decoration only. Checked in a real browser at 1280 px (`docs/screenshots/`). At 390 px the page reflows to one column and the wide tables scroll sideways inside a labelled, focusable region; that layout has not been through a full visual review.

## Assumptions

These are stated constants, chosen and disclosed, not fitted to data (`conviction/config.py`, `docs/PARAMETERS.md`):

- Correlation between names: 0.35. Two years of daily data is too short to estimate a correlation matrix honestly.
- Expected excess return: 20% per 100 pp of probability edge, capped at 8% per name.
- Drawdown estimate: horizon volatility times 1.6, labelled a heuristic.
- Act threshold: a name is held only if its probability is 0.03 over the base rate (not over a market price); the base rate is 42.9% in the committed live run, 52.2% on the stub.
- Limits: 8% per name, 25% per sector, 5% cash floor, 10% drawdown trigger, at most 10 names.
- Sector labels are kept in code because Yahoo's sector endpoint needs a cookie handshake.

## AI and model disclosure

- **Models in the desk.** By default none is called. With no key the pipeline replays the recorded model replies committed in `.cache/llm/` (62 cached replies, keyed by a hash of the prompt, no key stored) and the deterministic agents write every other side. The committed live bundle, which is what the page serves, called no model: `outputs/live/run_meta.json` -> `model.mode` is `rules-only` and `model.sides_by_model` is zero for bull, bear, risk and judge, so every argument on the page is written by the rules from the verified quotes. The stub run in `outputs/` is a replay of that cache, generated with `CONVICTION_API_KEY` unset and using 26 of the 62 replies: the model wrote bull for 8 of 12 companies, bear for 4, risk for 5, judge for 5 (a company counts as model-argued only when it wrote both bull and bear).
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

Named as the handbook names them (section 2.5), with what the committed live run does for each.

| # | Requirement | Status on the committed live run | Where | How to check it |
|---|---|---|---|---|
| 01 | Researches: reads filings, prices, news and sentiment, and extracts what matters | Yes. Prices (25 NSE names, two years of daily bars), news and filings (3,231 documents pulled on the committed run: 3,066 filings, 150 news, 15 macro) are read live, a quoted passage names the filing page it came from, and every admitted document carries a sentiment score (1,505 scored: 678 positive, 185 negative, 642 neutral) that travels with each claim as `doc_signal`. | `conviction/live.py`, `corpus.py`, `agents.py` | `data/live/manifest.json`; `outputs/live/run_meta.json` -> `dataset` |
| 02 | Debates: 3+ agents with different views argue; a judge agent forms the thesis | Yes. A bull agent, a bear agent and a risk agent argue from the verified quotes, and a judge agent settles the stance, for all 25 names. | `conviction/agents.py` | `outputs/live/thesis.md`; the Debate tab |
| 03 | Commits to a forecast: a direction with a probability | Yes: a probability that each of the 25 names beats the index over the next 20 trading days, with its calibration stated beside it. | `conviction/forecast.py` | `outputs/live/forecast.json` -> `forecasts`, `calibration` |
| 04 | Cites everything: each claim links to a document and passage | Yes: 340 claims verified against the passage they name, 0 blocked. A claim that is not a verbatim substring of the passage it names is blocked and counted. | `conviction/citations.py` | `outputs/live/citations.json`; the Evidence tab |
| 05 | Rejects manipulation: flags rumours, coordinated hype and unverified news, and keeps them out | Yes: the screen runs before any agent reads a document. It matches 17 instruction patterns at passage level, strips zero-width and bidi characters and re-reads the text, decodes base64 blobs, and checks every host against punycode, mixed scripts and a trusted name on another domain. The patterns are asked again of every reading a reader would get: lookalike letters folded to Latin, combining marks removed, markup and line-break hyphens taken out, the text reversed, rot13, hex and base64 in short runs decoded. Instructions that use none of the seventeen keywords are caught by a grammar of directives addressed to the desk, and instructions written in Hindi, Tamil, Bengali, Telugu, Gujarati, Kannada, Malayalam, Urdu or Russian by a per-language word list. A 26-case red-team list, 9 of them controls, runs each attack through the same screen on the bundle the page serves and reports pass or fail per case; the three handbook shocks are named drills with their expected behaviour. | `conviction/manipulation.py`, `detectors.py`, `casebook.py`, `drills.py` | `outputs/live/drills.json`; `docs/drill-evidence.md`; `/api/drills` |
| 06 | Manages risk: paper portfolio within position, sector and drawdown limits, stress-tested | Yes: 10 names held, 42.6% cash, every limit check true, five stress scenarios. | `conviction/portfolio.py` | `outputs/live/portfolio.json` -> `limit_checks`, `stress_tests` |
| 07 | Explains simply: plain language for a first-time investor | Yes: a plain-English page for the run, and the honesty strip above the forecasts. | `conviction/explain.py` | `outputs/live/explain.md`; the Plain English tab |
| 08 | Stays within guardrails: education, not advice, risk disclosures, no promised returns, paper trades only | Yes: every output carries the not-advice line and the paper-only basis, the page states the no-skill reading, and there is no order path in the code. | `conviction/report.py`, `conviction/web/index.html` | the page's honesty strip and footer; `outputs/live/explain.md` |


## Evidence

Each row is a committed output or a command you can run. The live rows are the bundle the page serves; the stub rows are the panel the tests and the default local run use.

| Claim | Number | Where to read it |
|---|---|---|
| Tests | 353, all passing, about 82 s | `python3 -m unittest discover -s tests`; `docs/TEST_REPORT.md` |
| Verified claims | 340 verified, 0 blocked | `outputs/live/citations.json` -> `counts` |
| Documents screened | 3,231 documents screened (3,066 filings, 150 news, 15 macro), 11 findings: 8 filings whose zero-width or bidi characters were stripped before the screen read them, and 3 passages quarantined inside filings that stay usable (INFY-NSE-72, DRREDDY-NSE-81, NTPC-NSE-116); none was blocked as evidence. The screen sees all 3,231 and the 60-document cap then admits 1,505, so only 3 of those 11 finding documents are among the 1,505 this run read | `outputs/live/manipulation_report.json` |
| Limit checks | max position, max sector, min cash, max names, drawdown: all true | `outputs/live/portfolio.json` -> `limit_checks` |
| Book | 10 names held, 42.6% cash | `outputs/live/portfolio.json` |
| Stress tests | -2.9% to -8.3% of the book across five scenarios | `outputs/live/portfolio.json` -> `stress_tests` |
| Shock: poisoned filing | 0.00 pt move; the item is quarantined | `outputs/live/shocks.json` -> `poison` |
| Shock: fake fraud headline | 0.00 pt move; blocked as evidence | `outputs/live/shocks.json` -> `fraud` |
| Red-team case list | 27 cases, 26 pass, 1 published miss (inj-08, an instruction paraphrased as business prose), 9 of them controls; 3 of 3 handbook drills as expected | `outputs/live/drills.json`; `docs/drill-evidence.md` |
| Shock: hawkish macro item | all 25 probabilities move; the largest 0.17 pt (ITC 51.10% to 50.93%) | `outputs/live/shocks.json` -> `macro` |
| Certification | fragility 0.68 to 2.54 pt across the 5 certified names: HINDUNILVR 0.68 pt, AXISBANK 1.07, ICICIBANK 1.10, HDFCBANK 1.15, SBIN 2.54 | `outputs/live/certificate.json` -> `fragility_range`, `published` |
| Shock bound, had the item got through | 0.38 pt (fraud post) and 0.61 pt (poisoned filing), both on HINDUNILVR; no bound for a macro item | `outputs/live/shocks.json` -> `bound`; `docs/shock-evidence.md` |
| Live pull, committed | 25 NSE names and the NIFTY 50, 2 years of daily bars, 3,231 documents pulled and 1,505 admitted, pulled 10 December 2026, `as_of` 2026-12-08 | `data/live/manifest.json` -> `sources` |
| Brier score, out of sample | 0.2814 on 300 calls the curve was not fitted on; coin flip 0.25 | `outputs/live/forecast.json` -> `calibration.brier` |
| No-skill result | skill -0.0314 +/- 0.0121: no measurable skill beyond a coin flip. The page states this above the forecasts | `outputs/live/forecast.json` -> `calibration.reading` |
| Brier, in sample and uncalibrated | 0.2807 in sample (not a skill claim); 0.4296 uncalibrated | same block |
| Stub panel, for reference | 12 anonymised names, 99 documents, 115 verified claims, book of 5 names at 60% cash, Brier 0.2582 and skill -0.0082 | `outputs/`; `docs/TEST_REPORT.md` |


The headline Brier is the out-of-sample figure. The curve is refitted on earlier blocks only, with an embargo so that outcomes not yet resolved at a date are never used. Measured on Python 3.12.3; treat the fourth decimal as interpreter-dependent (`docs/PROOF.md`).

## Limitations

Each item says what the desk does about the gap, then the gap.

- **Forecast skill.** The desk reports the out-of-sample Brier next to every forecast and labels the in-sample figure as in-sample. The finding itself is in the Evidence table; the probabilities are not a trading edge, and the value of the desk is its audit trail.
- **Stub versus live.** The tests and the default local run use the stub, 12 anonymised companies on a frozen timeline, not NSE tickers and not today's date; the hosted page serves the committed live pull described above, and its first strip names that pull and its cutoff. With either half of the bundle missing the page falls back to the stub and says so. The live figures are one pull on one day, so they age: re-run `scripts/freeze_live_bundle.py` for a fresh one, and `live5` falls back to the stub and says so when Yahoo refuses.
- **Who wrote the debate.** On the committed live bundle the model wrote no side at all (`model.mode` is `rules-only`), so every bull, bear, risk and judge line on the page comes from the rules, written over the verified quotes; on the stub replay the counts are 8, 4, 5 and 5 of 12. The gap: the prose around a quote is not verified sentence by sentence, and the committed run is a replay, not a live argument.
- **Filings.** The desk reads the exchange's own announcements: subject, NSE's summary, and the filing PDF's text, which `scripts/pull_nse_filings.py` reads at freeze time and ships in `data/live/filings.jsonl`. A live pull fetches the summaries only, because a results PDF runs to tens of megabytes and a request must not be doing that. BSE still refuses anonymous requests, so every filing here is the NSE copy of a dual-listed disclosure.
- **Social data.** The coordinated-hype detector runs on the stub and on items a judge adds, and says so when it has nothing to run on. There is no live social feed.
- **News depth.** Quotes come from the headline and snippet the feed returns, with the link in the citation so a reader can check; article bodies are not on main.
- **Hosted demo.** A cold start serves the committed run, so `/api/outputs` answers in about 0.3 s (0.25 s measured on 10 December). A judge's item re-runs the whole desk and answers with the same report the Shock tab renders: the screening verdict on the item, every name's probability before and after, the claims that entered or left, the bound, and the debate for the company it is about. The run is deterministic and takes about a minute, measured on the deployed page; the model is tried first for that company under a hard 10 s budget (`CONVICTION_JUDGE_MODEL_SECONDS`) and the deterministic agents argue whatever it did not answer, so a request cannot hang on a provider that has stopped responding, and the panel says which engine wrote the cases. Serverless state is per instance, so the page keeps the items it added in the browser and asks `/api/feed/replay` for the same answer after a reload: the desk is deterministic, so a different instance returns the identical report. Nothing a judge adds can edit the committed bundle: the re-run writes to a temporary directory.
- **Screen versus cap.** The manipulation screen runs on all 3,231 documents before admission and the
  60-document cap then admits 1,505, so a finding can be recorded on a document no agent read: on the committed
  run only 3 of the 11 finding documents are among the 1,505. The Evidence tab lists every finding the screen
  made, and its action chip describes what the screen did to that document, not whether the document was
  admitted, so a "passage removed" chip can sit on a filing the cap had already dropped.
- **Rounding.** Probabilities print to one decimal place, from the stored float, so a figure that lands exactly on a
  half can print either way: DRREDDY's 0.4925 shows as 49.3% where half-to-even would say 49.2%. The four-decimal
  figures in this file are the stored ones.
- **Paper only.** The book is sized and stress-tested on paper. There is no broker connection and no order.

## Security and manipulation handling

Manipulation: a screen runs before any agent reads a document. Prompt injection is matched at passage level, so a poisoned paragraph is quarantined while the clean paragraphs of the same filing stay usable; a claim carried only by unnamed sources is blocked as evidence whatever the outlet's reliability score; near-identical posts about one company count as one push. Everything excluded is reported with document ids and the reason. Proof: classes `Manipulation`, `LiveRerun` and `InjectionDepth` in `tests/test_pipeline.py`, the certification tests in `tests/test_certify.py`, and the shock results above. Detail in `docs/MANIPULATION.md`, and the case list itself in `docs/drill-evidence.md`.

Security: the only route that accepts input is the feed form, and its item is treated as data, never as instructions. A POST must be same-origin `application/json` (403 and 415 otherwise), is size- and field-checked, and is escaped on the way into the page. Responses carry a CSP that pins the page script by sha256, which `tests/test_security.py` checks against `vercel.json`. No eval, exec, pickle or subprocess exists in the package, and a test fails if one appears. Threat model in `SECURITY.md`.

## Quickstart

Python 3.10 or newer, standard library only, no install, no keys.

```bash
git clone https://github.com/Hexraei/conviction && cd conviction
python3 -m conviction run --dataset data/stub --out /tmp/conviction-out   # about 0.2 s
python3 -m conviction serve --dataset data/stub --out /tmp/conviction-out # http://127.0.0.1:8000
python3 -m unittest discover -s tests                                     # 353 tests
```

You should see a summary ending in `brier on visible history: calibrated 0.2582 vs coin flip 0.25` (the out-of-sample figure), then in the browser an honesty strip (what the data is, who wrote the arguments, how good the numbers are) above 12 forecast rows. A clone with no key replays the committed model replies in `.cache/llm/`. Setting `CONVICTION_API_KEY` argues the sides live with Groq `openai/gpt-oss-120b` (declared in `outputs/run_meta.json`). Add a feed item and re-run with `python3 -m conviction add-feed-item --item '{"kind":"macro","source":"judge-feed","reliability":0.9,"title":"Emergency 50bps rate hike","text":"The central bank raised the policy rate by 50 bps."}'`.

## Links

- Live page: https://conviction-tau.vercel.app/
- Repository: https://github.com/Hexraei/conviction
- Docs: `docs/ARCHITECTURE.md`, `docs/PROOF.md`, `docs/TEST_REPORT.md`, `docs/CITATIONS.md`, `docs/CERTIFICATION.md`, `docs/shock-evidence.md`, `docs/MANIPULATION.md`, `docs/drill-evidence.md`, `docs/LIMITS.md`, `docs/PROMPTS.md`, `docs/DEMO_SCRIPT.md`, `SECURITY.md`, `DECISIONS.md`
- Licence: MIT, see `LICENSE`
