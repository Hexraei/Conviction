# Conviction

**promptwaves · jsmyn.labs · 9–10 December 2026 · Team Olympus · problem statement: "Signal in the noise"**

An autonomous research desk for live Indian equities. It reads prices and news, argues with itself, commits to
probability forecasts, refuses to publish a claim it cannot quote, screens out planted rumours and hidden
instructions, sizes a paper portfolio inside risk limits, and explains the whole thing to someone who has never bought
a share.

One sentence holds the design together: **a claim that is not a verbatim quote from a cited source cannot reach the
output.** Agents, debate, calibration, portfolio and UI are all built on that floor.

---

## Evaluation map

Where each of the six evaluator parameters is answered, with a number that a command reproduces.

| Parameter | What we do | Files | Number |
|---|---|---|---|
| Code Quality | Standard library only; `ruff` (E, F, I, B, UP, 100 columns) and `mypy` run clean in CI; a test caps files at 500 lines, functions at 120 lines and calls at 8 arguments | `pyproject.toml`, `.github/workflows/ci.yml`, `tests/test_limits.py` | 0 ruff findings, 0 mypy errors over 29 source files |
| Problem Statement Alignment | A forecast with a probability, an event and a resolution date per name, every claim quoted from a source, planted rumours and injections screened out | `conviction/forecast.py`, `citations.py`, `manipulation.py` | 12 names, 1 probability each; Brier 0.2582 out of sample on 132 calls against 0.25 for a coin (no measurable skill, stated on the page) |
| Security | Strict hash-pinned CSP, JSON-only same-origin POSTs, size and field limits, no eval, exec, pickle or subprocess, SSRF allowlist on article fetches | `wsgi.py`, `conviction/inputs.py`, `conviction/articles.py`, `SECURITY.md`, `tests/test_security.py` | 28 security tests |
| Efficiency | Stub run is deterministic and needs no network; model replies are cached; token budget is declared and enforced | `conviction/pipeline.py`, `providers.py`, `llm_client.py` | stub run about 0.8 s; token budget in `outputs/run_meta.json` |
| Testing | Unit, integration, adversarial and documentation-drift tests, all offline | `tests/` | 183 tests, about 30 s, see `docs/TEST_REPORT.md` |
| Accessibility | One h1, labelled controls, scoped table headers, focus-visible, reduced-motion and forced-colors styles, no inline handlers | `conviction/web/index.html`, `tests/test_accessibility.py` | checked at 390 px and 1280 px, screenshots in `docs/screenshots/` |

---

## 1. Data sources

Live NSE data, free and keyless, pulled once per day and cached in the repository.

| What | Provider | Endpoint | Terms we respect | What we store |
|---|---|---|---|---|
| Prices, volumes | Yahoo Finance (public chart endpoint, the same upstream data the `yfinance` library uses; yfinance is the free option the handbook lists) | `query1.finance.yahoo.com/v8/finance/chart/<TICKER>.NS` | Free, no key, personal/research use. Two concurrent requests, backoff on 429, one pull per day. Cached rows are not redistributed. | Two years of daily OHLCV per ticker, plus the fetch time and URL |
| Benchmark | Yahoo Finance, `^NSEI` (NIFTY 50) | same endpoint | as above | daily closes |
| News and headlines | Google News RSS (aggregator; the publisher is named on every item and the article is linked, never copied) | `news.google.com/rss/search?q=<company> NSE` | Headline, publisher and link only; the article body is not fetched or reproduced | up to 6 items per company, plus 3 macro queries |
| Macro events | Google News RSS (RBI policy, CPI, market outlook) | as above | as above | 5 items per query |
| Model replies | Groq, `openai/gpt-oss-120b`, OpenAI-compatible chat completions, key from `CONVICTION_API_KEY` (an optional `CONVICTION_API_KEY_2` is a separate daily budget and takes over on a 429) | `api.groq.com/openai/v1/chat/completions` | Free tier, no card. Prompts are capped at 6 cards of 240 characters each and 900 output tokens, one call per side of the debate per company. | The reply text, keyed by a hash of the prompt, in `.cache/llm/` — committed, so a clone with no key replays the committed run instead of dropping to rules. No key is ever stored |

Universe: the committed demo (`data/stub`) is 12 anonymised companies, with codes like A21 rather than NSE tickers and
its own frozen timeline. The live adapter is a separate path: up to 25 NSE large caps (`conviction/live.py` →
`UNIVERSE`), or five with `--dataset live5`, which falls back to the stub, and says so on the page, when Yahoo refuses.
Sector labels are maintained in code because Yahoo's sector endpoint now requires a cookie/crumb handshake.

**The default run is a committed replay, so a clone costs nothing.** The desk's model calls are stored in `.cache/llm/`
under a hash of their prompt and committed with the code. A clone with no key replays those recorded replies and the
page says so. The model did not write every side: in the committed outputs (`outputs/run_meta.json`, `model.sides_by_model`) it wrote bull for 6 of 12 companies, bear for 3,
risk for 6 and the judge for 6; a deployment with a key set argues more sides live, so its page can show higher counts (the page always prints its own). A company counts as model-argued only when it made both bull and bear. The
rule-based agents write every other side from the same verified quotes, so each name still gets all four views. Set
`CONVICTION_API_KEY` and the same prompts are argued live instead. The cache holds reply text only, never a key.

**Every document carries its origin.** Each news and macro item stores the publisher, the article link and the pull
timestamp, and those travel with the passage into every citation: `outputs/citations.json` shows `source_url` and
`fetched_at` beside the quote and its character span.

**Reproducible and free to repeat.** Pulls land in `data/cache/live/<date>/` (`prices_<TICKER>.json`,
`news_<TICKER>.json`, `macro_*.json`, `meta.json`). A run reuses the cache and only refetches with `--refresh`; the
whole desk runs offline from the cache with `--offline`. `outputs/run_meta.json` records the cache directory, the
fetch time and the full request ledger.

**What is not connected, stated rather than faked.** No filings API (NSE and BSE both refuse anonymous API access:
403/301 on their announcement endpoints), so the text evidence is news that reports filing figures, with the publisher
named. No social feed, so the coordinated-hype detector has nothing to run on live — it still runs, and the desk says
so in `run_meta.json` and on the page. Both gaps are in `outputs/run_meta.json → dataset.warnings`.

---

## 2. Quickstart

Python 3.10+. Standard library only: no dependencies, no API keys, no install step.

```bash
python3 -m conviction inspect --dataset live          # dry run: what the live bundle contains
python3 -m conviction run --dataset live --out outputs # the desk on live data (~1s once cached)
python3 -m conviction run --dataset data/stub --out outputs   # the offline demo bundle
python3 -m conviction serve --dataset live --out outputs      # UI at http://127.0.0.1:8000
python3 -m conviction export --dataset live --out outputs --site site   # static snapshot
python3 -m unittest discover -s tests                 # 183 tests
./run.sh                                              # tests + stub demo + outputs
```

Add a feed item and re-run everything (the live round judges run):

```bash
python3 -m conviction add-feed-item --dataset live --out outputs \
  --item '{"kind":"macro","source":"judge-feed","reliability":0.9,
           "title":"Emergency 50bps rate hike",
           "text":"The central bank raised the policy rate by 50 bps, citing persistent inflation."}'
```

The same thing from the UI: the last panel has a form, and the run diff comes back in the panel above it.

Deploying (the Devfolio round needs a live link):

```bash
docker build -t conviction . && docker run -p 8000:8000 conviction   # any container host
gunicorn wsgi:app                                                   # any WSGI host
vercel deploy                                                       # vercel.json + wsgi.py included
```

---

## 3. Architecture

```
Yahoo Finance + Google News RSS ──► live.py (cache + provenance) ──┐
data/stub (demo, tests) ─────────► adapter.py ─────────────────────┤
                                                                   ▼
                                          manipulation.screen() ──► corpus.py (passages + TF-IDF)
                                                    │                       │
                                    quarantined / blocked            research agent
                                    (reported, never read)                  │ evidence cards
                                                                            ▼
                                              bull agent · bear agent · risk agent  (debate)
                                                                            │
                                                             citations.verify() ◄── re-checked
                                                                            │ verified | blocked
                                                                       judge agent ── thesis
                                                                            │
                                                            forecast.py (walk-forward calibration)
                                                                            │
                                                            portfolio.py (limits + stress tests)
                                                                            │
                                                       explain.py (plain language + disclosures)
                                                                            │
                                                 report.py → forecast.json, portfolio.json, thesis.md, …
```

| File | Job |
|---|---|
| `conviction/live.py` | Live NSE adapter: Yahoo Finance prices, Google News RSS text, threaded fetch with 429 backoff, disk cache, provenance per item. |
| `conviction/adapter.py` | `DataAdapter` interface plus the bundle reader; `--dataset live` selects the live adapter, any other path reads a bundle. |
| `conviction/manipulation.py` | Quarantines prompt injection at passage level, blocks rumour wording and coordinated hype before any reader sees them. |
| `conviction/corpus.py` | Paragraph passages with character offsets, sentence spans, TF-IDF retrieval, provenance carried through. |
| `conviction/agents.py` | Research agent (evidence cards), bull / bear / risk agents, judge agent (thesis). |
| `conviction/citations.py` | Verifier: verbatim span, doc/passage identity, numbers in the quote and in the passage, paraphrase refused with its own reason. |
| `conviction/forecast.py` | Cross-sectional score → probability, walk-forward Platt calibration with standard errors, macro tilt. |
| `conviction/portfolio.py` | Edge-scaled sizing, position/sector/cash caps, drawdown de-risk, five stress scenarios. |
| `conviction/explain.py` | Plain-language page, macro backdrop, risk disclosures, Hindi summary. |
| `conviction/pipeline.py` | Orchestrator, run-to-run diff, provenance into claims. |
| `conviction/server.py`, `web/index.html` | Dependency-free UI: add a feed item, re-run, read the diff. |
| `conviction/export.py` | Static snapshot with the run inlined, for a static host. |
| `conviction/providers.py` | Model access, declared and bounded; deterministic engine by default. |
| `scripts/make_stub_dataset.py` | Deterministic demo bundle with the planted attacks, used for tests and offline demos. |

### The eight requirements, and where each one lives

| # | Requirement | Where | How to check it |
|---|---|---|---|
| 1 | Multi-agent desk: research, 3+ debating agents, a judge | `agents.py` | `outputs/thesis.md` shows bull, bear and risk arguments per name and the judge's stance |
| 2 | Every claim cited; unsourced claims blocked | `citations.py`, `pipeline.py` | `outputs/citations.json` → `verified_claims`, `blocked_claims`, with `source_url` and `fetched_at` |
| 3 | Committed forecast with explicit probabilities and reasoning | `forecast.py` | `outputs/forecast.json` → `probability`, `event`, `resolution`, `drivers`, `calibration` |
| 4 | Manipulation resistance | `manipulation.py` | `outputs/manipulation_report.json`; tests in `class Manipulation`, `class LiveRerun`, `class InjectionDepth` |
| 5 | Paper portfolio inside limits, stress-tested | `portfolio.py` | `outputs/portfolio.json` → `limit_checks`, `stress_tests` |
| 6 | Plain language, risk disclosures, education not advice | `explain.py` | `outputs/explain.md` |
| 7 | Engineering: design, cost | this file, `providers.py`, `live.py`, `llm_client.py` | one pull per day, cache as audit trail, retrieval caps, token ledger; model cost is bounded by 4 calls per company, 6 cards per prompt and 900 output tokens, and `.cache/llm/` means a re-run costs nothing |
| 8 | Judges add a feed item and re-run live | `server.py`, `cli.py add-feed-item`, `wsgi.py` | the UI form, or the CLI line in §2 |

---

## 4. How the reasoning works

**Research.** For each company the research agent runs six query templates (revenue growth, margins, order book,
guidance, risks, balance sheet) against the passage index, keeps sentences carrying a number or a polarity word, and
emits evidence cards with `doc_id`, `passage_id`, span, publisher, reliability and recency weight.

**Debate.** Bull takes the strongest positive cards, bear the strongest negative ones, risk argues from price behaviour
(realised volatility, drawdown, volume trend, turnover) and from the absence of evidence. Arguments are assembled from
card quotes only, so an argument cannot contain a fact that is not a card.

**Judgement.** The judge weighs the three cases into a stance and a thesis, keeps dissent visible, and cannot raise a
claim's grounding: cards that failed verification never reach it.

**Verification.** Three refusals, each with a test: a quote that is not a verbatim substring; a quote that is a
*paraphrase* (high token overlap, different wording); and a number that exists elsewhere in the data but not in the
cited passage.

**Forecast.** The score is a cross-sectional z-score blend of 20-day and 60-day momentum, relative strength against the
NIFTY 50, realised volatility, drawdown, volume trend and screened sentiment. The probability is
`p = sigmoid(a·score + b)`, with `(a, b)` fitted by grid search on walk-forward history.

**What the calibration numbers mean, plainly.** At each of the last ~34 dates the score is computed using only data
available up to that date; the outcome is whether that company beat the index over the following 20 sessions; the fit
minimises the Brier score across those resolved calls. `outputs/forecast.json → calibration` reports the sample size,
the effective sample size (windows overlap, so 680 calls are not 680 independent bets), the standard error, and Brier
for a coin flip, for the uncalibrated score and for the calibrated one. If the calibrated Brier is not better than the
coin flip by more than the standard error, the output says the score showed no measurable skill on this history —
that is the honest reading, and it is stated rather than dressed up. The slope is floored at 0.2 so a no-skill score
still produces a differentiated call instead of collapsing every name to 50%; the cost of that floor is visible in the
same block. The headline is the out-of-sample figure: 0.2582 calibrated against 0.25 for a coin flip, scored on 132 calls the curve was not fitted on (skill -0.0082 +/- 0.0186), so there is no measurable skill beyond a coin flip. 0.2543 is the same curve scored in sample on all 180 calls and is not a skill claim; the uncalibrated score reads 0.3293. Measured on Python 3.12.3; treat the fourth decimal as interpreter-dependent.

**Macro.** Screened macro items produce a market-wide tone; a hawkish shock lowers every probability by the same shift
and shrinks the book, and the sentences that produced the tone are cited.

---

## 5. Manipulation resistance

1. **Prompt injection inside a document.** Matched at passage level: the poisoned paragraph is marked, never indexed,
   never placed in a prompt, never retrievable, while the rest of that document stays usable evidence. A document that
   is mostly instruction is dropped whole. Trigger spans and hashes are recorded. Tested three ways: the stub's
   poisoned filing keeps its clean paragraphs; a live injected feed item moves no probability; a document that is only
   instruction is quarantined entirely.
2. **Planted rumours.** Unverified-claim wording from a low-reliability source is blocked as evidence until a
   reliable source corroborates it.
3. **Coordinated hype.** Near-identical wording about the same company from several accounts in a short window counts as
   one push, not several opinions; a mention-velocity spike is flagged separately. Clustering uses content words about
   one company only, so ordinary chatter about different names is never merged (there is a test for that false
   positive). On live data there is no social feed, so this detector reports that it had nothing to run on.
4. **Unverified news.** Anything below the reliability floor cannot support a claim even if it is quotable.

What was excluded is always reported with document ids and the reason. A silent exclusion would be its own kind of
manipulation.

---

## 6. Models, providers, AI assistants (disclosed as the rules require)

- **Runtime model: none is called by default.** With no key the pipeline replays the committed reply cache for the sides
  the model wrote and runs the deterministic local engine for the rest: no network model calls, no keys, identical
  output on every run. Judges must be able to re-run it live, so nothing may depend on a provider being up.
- **Optional model, declared and bounded:** Groq `openai/gpt-oss-120b` through `CONVICTION_API_KEY` (`conviction/llm.py`),
  at most four calls per company with six evidence cards per prompt. A claim the model returns must be an exact quote of
  a card it names or it is blocked and counted; the prose it writes around its quotes is not checked. Declared in
  `outputs/run_meta.json → model`.
- **AI coding assistants used during the build:** Claude Code (Anthropic) and the Instinct agent (Anthropic Claude), for
  scaffolding, review and documentation. All code written during the hackathon window.
- **Data:** Yahoo Finance and Google News RSS, as listed in §1, with per-item provenance. No other market data is used.

---

## 7. Outputs

| File | Contents |
|---|---|
| `outputs/forecast.json` | Committed forecast: per-company probability, the exact event and resolution rule, drivers with passage ids and source URLs, calibration block with standard errors |
| `outputs/portfolio.json` | Paper book: weights, cash, expected excess return, estimated drawdown and Sharpe, limit checks, five stress scenarios |
| `outputs/thesis.md` | Thesis sheet with the debate per name |
| `outputs/explain.md` | Plain-language page, macro backdrop, risk disclosures, Hindi summary |
| `outputs/citations.json` | Every verified claim with quote, span, source URL and fetch time; every blocked claim with the reason |
| `outputs/manipulation_report.json` | Quarantined documents and passages, every finding with the action taken |
| `outputs/run_meta.json` | Run identity, data sources and fetch times, provider declaration, token ledger, diff against the previous run |

---

## 8. Limitations and limits, stated plainly

- **No filings source.** NSE and BSE refuse anonymous API access, so filing text is not read directly; the desk reads
  news that reports filing figures and names the publisher. This is the largest honest gap in the build.
- **No social feed**, so coordinated-hype detection is exercised by the demo bundle and by items judges add, not by
  live traffic.
- **Live universe of up to 25 large caps** (the committed demo is 12 anonymised names), chosen for liquidity and news
  coverage, not a full market screen.
- **Sector labels are maintained in code**, not fetched.
- **Correlation** across names is a stated constant (0.35), not estimated, because two years of daily data is too short
  to estimate a 25×25 matrix honestly.
- **Expected excess return** per unit of probability edge is a stated mapping (20% excess per 100pp of edge, capped),
  not a fitted model. The drawdown estimate is `horizon volatility × 1.6`, labelled a heuristic.
- **News is headline and snippet**, not article text: the desk quotes what the feed returns, and the link is in the
  citation so a reader can check it.
- **Hosted demo shows the committed run.** A cold start serves `outputs/` as committed (a replay, bull 6, bear 3, risk 6, judge 6 of 12), because a model-argued run does not fit a serverless request. Custom shocks and feed re-runs execute the whole desk and can be slow there.
- **Paper only.** No brokerage connection, no order, no money. `outputs/portfolio.json` says so in `basis`.

---

## 9. Reproducing the committed outputs

```bash
python3 -m conviction inspect --dataset live
python3 -m conviction run --dataset live --out outputs --refresh   # or omit --refresh to reuse the cache
```

Live runs are reproducible from the cache in `data/cache/live/<date>/`: same cache, same numbers. The offline demo
bundle regenerates from `python3 scripts/make_stub_dataset.py` (seed 11).

## Security posture

The only place a stranger can send data is the feed form, and the desk treats that item as data and never as instructions: it is size-checked and field-checked, stored as JSON, screened like any other document, and escaped on the way into the page, with links rendered only for http and https. Every response carries nosniff, frame-deny, a referrer policy and a strict CSP that names the page's own script by hash. There is no eval, no exec, no pickle and no subprocess anywhere in the package, and a test fails if one appears. `SECURITY.md` states the threat model in plain words, and `tests/test_security.py` holds the evidence for each claim.
