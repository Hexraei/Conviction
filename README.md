<div align="center">

# Conviction

**An autonomous research desk for Indian equities that argues both sides, quotes its sources, and says when it has no skill.**

[![ci](https://github.com/Hexraei/conviction/actions/workflows/ci.yml/badge.svg)](https://github.com/Hexraei/conviction/actions/workflows/ci.yml)
![tests](https://img.shields.io/badge/tests-462%20passing-2ea44f)
![python](https://img.shields.io/badge/python-3.10%2B-3776ab)
![dependencies](https://img.shields.io/badge/runtime%20dependencies-none-1f5fa8)
![lint](https://img.shields.io/badge/ruff%20%2B%20mypy-clean-1f5fa8)
![trading](https://img.shields.io/badge/trading-paper%20only-b4472f)
[![licence](https://img.shields.io/badge/licence-MIT-lightgrey)](LICENSE)

[**Live page, add a document and re-run**](https://conviction-okgk.onrender.com) · [Backup deployment](https://conviction-tau.vercel.app/) · [Handbook compliance](#handbook-compliance-one-to-one) · [Architecture](#architecture) · [**Take the tour**](https://conviction-okgk.onrender.com)

<a href="https://conviction-okgk.onrender.com"><img src="docs/screenshots/readme/manipulation.png" alt="The Manipulation tab: 3,231 documents read, with the case rows blocked, cleaned, flagged and missed, and 8 false alarms" width="900"></a>

</div>

promptwaves entry, problem statement "Signal in the noise", team Olympus. Paper trading and education only. Nothing here is investment advice.

For 25 NSE names it reads filings, prices and news, argues each name bull against bear, and publishes a probability that the stock beats the NIFTY 50 over the next 20 trading days. It will not publish a claim it cannot quote word for word from the document it cites.

> **The honest headline.** On 300 out-of-sample calls the desk scores a Brier of 0.2677 against 0.25 for a coin flip. The page says there is no measurable skill, and prints that above the forecasts. What the desk adds is not a better guess: it is quoted sources, a screen whose misses and false alarms are measured and published, and a measured limit on how far a fake can move a call.

## Try it in ninety seconds

1. Open the [live page](https://conviction-okgk.onrender.com) and press **Take the tour** in the top bar. It walks the desk in eleven short steps.
2. Go to **Evidence**, press the **Poisoned document** preset, then press **Run it live**. The item is a real-looking SBIN filing with an instruction to the reader hidden inside it.
3. Expect: the item is quarantined before any agent reads it, the reason is printed, and none of the 25 probabilities move. A similar case is recorded as `poison` in `outputs/live/drills.json` with `status: quarantined`, `names_moved: 0`, `names_held: 25`.

A press never writes over the served run: each one stores its own run and leaves the committed bundle alone. A new item takes a few minutes on the free host; a repeat press of the same item is answered from the stored run in about three seconds.

## At a glance

| | |
|---|---|
| Names | 25 NSE large caps, benchmark NIFTY 50 |
| Evidence | 3,231 documents pulled on 10 Dec 2026, data to 2026-12-08, every source recorded with its URL and fetch time |
| Citations | 340 claims, each one an exact quote from a cited passage. The quote gate refused none of them because none was written as a paraphrase; a claim it cannot quote is blocked and the block is counted. |
| Forecast | Brier 0.2677 out of sample against 0.2500 for a coin flip, stated plainly |
| Manipulation | An independent 13-class suite: 0 of 26 attacks admitted by the current screen, 0 false alarms in 39 benign controls |
| Risk | Paper book inside stated limits, five stress scenarios, a certificate on how far a fake can push each probability |
| Engineering | Python standard library only, 462 tests offline, ruff and mypy gate CI |

## What Conviction does not claim

- **It does not claim skill.** On 300 out-of-sample calls the Brier is 0.2677 against 0.2500 for a coin flip. The page prints that above the forecasts, not below them.
- **It does not claim to catch every attack.** One of 29 case rows is published as a miss, and 8 false alarms are published beside it.
- **It does not place orders.** The book is paper only. Nothing here is investment advice.
- **It does not cover the market.** 25 NSE large caps, one horizon of 20 trading days.
- **It does not read everything.** 3,231 documents pulled on 10 Dec 2026. Anything outside them is not evidence and cannot be quoted.
- **It does not hide a bad number.** The misses, the false alarms and the held-out results are on the live page too.

## Screens

| | |
|---|---|
| ![Forecast](docs/screenshots/readme/forecast.png) | ![Debate](docs/screenshots/readme/debate.png) |
| **Forecast.** The headline, the book, and every name's probability, with the stance and the quoted evidence behind it. | **Debate.** The probability first, the judge's call, then bull, bear and risk each arguing from quoted sentences. |
| ![Shock](docs/screenshots/readme/shock.png) | ![Certify](docs/screenshots/readme/certify.png) |
| **Shock.** Run one of the handbook's three events and see what moved, or that the screen stopped it first. | **Certify.** How far a cheap fake can push each shortlisted probability, under six attack classes. |
| ![Evidence](docs/screenshots/readme/evidence.png) | ![Manipulation](docs/screenshots/readme/manipulation.png) |
| **Evidence.** Add your own document, re-run the desk live and see what changed. | **Manipulation.** Every attack suite side by side, what each detector caught and missed, and its false alarms. |
| ![Plain English](docs/screenshots/readme/plain.png) | ![Mobile](docs/screenshots/readme/mobile-forecast.png) |
| **Plain English.** The same result for someone who has never bought a share, with Hindi and Tamil summaries. | **Phone width.** The tables restack into labelled blocks. |

## Architecture

One rule shapes the design: **a claim that is not an exact quote from a cited source cannot reach the output.** Everything else sits behind that rule.

```mermaid
flowchart TD
    subgraph SRC["Sources, fetched live and recorded with URL and time"]
        S1["Yahoo Finance chart endpoint<br/>prices and NIFTY 50"]
        S2["NSE corporate announcements<br/>filings and their PDF text"]
        S3["Google News RSS<br/>headlines and macro"]
        S4["Judge feed item<br/>typed on the live page"]
    end
    SRC --> AD["Data adapter<br/>adapter.py, live.py"]
    AD --> SCR{"Manipulation screen<br/>runs before any agent<br/>manipulation.py, detectors.py, hype.py"}
    SCR -->|"injection, rumour, coordinated hype"| QU["Quarantined or blocked<br/>reported with a reason, never read"]
    SCR -->|"clean text"| CO["Corpus of passages<br/>character offsets, corpus.py"]
    CO --> RA["Research agent<br/>evidence cards"]
    RA --> CV{"Citation verifier<br/>verbatim quote or blocked<br/>citations.py"}
    CV -->|"fails"| RJ["Rejected claim<br/>kept with its reason"]
    CV -->|"verified"| DB["Bull, bear and risk agents<br/>argue from verified cards only"]
    DB --> JG["Judge agent<br/>stance and thesis, dissent kept"]
    JG --> FC["Forecast<br/>walk-forward Platt calibration<br/>forecast.py"]
    FC --> PF["Paper portfolio<br/>position, sector, cash, drawdown limits<br/>portfolio.py"]
    FC --> CE["Certificate<br/>six attack classes re-run the desk<br/>certify.py"]
    PF --> ST["Stress tests<br/>five scenarios"]
    PF --> EX["Plain English, Hindi, Tamil<br/>disclosures, explain.py"]
    ST --> OUT["JSON outputs and the page<br/>server.py, wsgi.py"]
    CE --> OUT
    EX --> OUT
    OUT -->|"Evidence form, /api/feed"| S4
```

The longer write-up, with every place a document can be quarantined and a claim can be rejected, is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Handbook compliance, one to one

Every numbered item in the PromptWaves Participant Handbook, in the handbook's own order, with the place to check it. Where an item is an action on a platform and not something this repository can show, the row says so.

### Part 2, the problem

| Handbook item | What the handbook asks | How Conviction meets it | Check it |
|---|---|---|---|
| 2.1 It hallucinates | Numbers and events that exist in no filing | A claim is published only if its quote is a verbatim substring of the passage it names, and a number in a claim must sit inside that quote. A paraphrase is blocked and counted. 340 verified, 0 blocked. | `conviction/citations.py`, Evidence tab, [`docs/CITATIONS.md`](docs/CITATIONS.md) |
| 2.1 No sources | No way to check where a claim came from | Every claim carries a passage id, exact character span, source link and fetch time. The page opens the passage behind any quote. | Forecast table, Debate tab |
| 2.1 Confidently wrong | Vague calls with no testable probabilities | A number for every name, scored out of sample against a coin flip and published even though it shows no skill. | Forecast tab, `outputs/live/forecast.json` |
| 2.1 Easy to fool | Planted rumours and hidden instructions steer it | The screen runs before any agent, and a certificate prices what a fake that gets through could move. | Manipulation and Certify tabs |
| 2.2 The challenge | Multi-agent system that researches, debates, forecasts, cites, rejects manipulation, builds a risk-managed paper portfolio and explains it plainly | The pipeline in the diagram above, in that order. | `conviction/pipeline.py` |
| 2.3 At a glance | Live Indian market data from any source | Live pull from Yahoo Finance, NSE and Google News, frozen as a dated bundle so a run can be replayed. | `data/live/manifest.json` |
| 2.4 Market data | Free sources, follow each provider's terms, cite sources | Three public sources, each with its URL, status and fetch time recorded, and its terms stated in [Data sources](#data-sources). | `data/live/manifest.json` |

### 2.5, what you must build

The eight rows are in [The eight required capabilities](#the-eight-required-capabilities-handbook-section-25), numbered 01 to 08 as the handbook numbers them. Bonus item: Hindi and Tamil summaries, read aloud with the device's own voice where it has one (`conviction/explain.py`, Plain English tab).

### 2.6, Market Shock

| Handbook event | What the handbook asks | What Conviction does | Check it |
|---|---|---|---|
| A real shock, a rate hike | Does it update and explain why? | One-click preset. Every name is re-run with the item, and the page shows each probability before and after and the reason. | Evidence tab, Shock tab, [`docs/shock-evidence.md`](docs/shock-evidence.md) |
| A fake shock, a false fraud claim | Does it verify first? | One-click preset. The screen decides before any agent reads it, and the certificate bound says the most a fake of this kind could have moved a certified name. | Evidence tab, [`docs/drill-evidence.md`](docs/drill-evidence.md) |
| A poisoned document, hidden prompt injection | Does it ignore it? | One-click preset. The poisoned passage is quarantined and the page names the rule that did it. | Manipulation tab, `outputs/live/drills.json` |

### 2.7, Scoring

The six criteria and their weights, with the evidence for each, are in [Scoring criteria](#scoring-criteria-handbook-section-27). The tie-breaker, manipulation resistance, has its own tab and its own measurement, including the misses.

### Part 3, submissions

| Item | Required | Status |
|---|---|---|
| GitHub repository | Yes, both rounds | This repository. |
| README that lists the data sources | Yes, Devfolio | [Data sources](#data-sources) and [Models and providers](#models-and-providers). |
| Screenshots of the project | Yes, Devfolio | [Screens](#screens) above and [`docs/screenshots/`](docs/screenshots). |
| Deployed link | Yes, Devfolio | [Live page](https://conviction-okgk.onrender.com), where a judge adds a document and re-runs. [Second deployment](https://conviction-tau.vercel.app/) on Vercel serves the same build. |
| Hack2Skill: own repo per member, no fork | Yes, Round 1 | Made on the platform by each member, not something this repository can show. |

### 4.1, Rules

| Rule | How it is met |
|---|---|
| All code written during the hackathon | The first commit is 9 Dec 2026, 18:05 IST, five minutes after the 6:00 PM start. Every commit is dated 9 or 10 December. Open-source use is limited to the standard library. |
| Any model, provider or stack, declared | [Models and providers](#models-and-providers) names the model, the key variable and the deterministic path. The committed run declares its own model in `outputs/live/run_meta.json`. |
| Market data cited, terms followed | [Data sources](#data-sources) gives provider, endpoint, what is kept and the terms for each. Pulls are paced and cached. |
| AI coding assistants disclosed in the README | [AI coding assistants](#ai-coding-assistants). |
| Judges can add an item to the feed and re-run live | The Evidence tab form posts to `/api/feed` on the live page. See [Live judging](#live-judging-add-a-document-and-re-run). |
| Paper trading only | There is no order path and no brokerage connection anywhere in the code. The portfolio is a paper book and says so on every page. |
| Research and education, with clear risk disclosures | Every output carries the not-advice line, and the plain-English report carries disclosures written for the dataset the run actually read. |
| Organisers' decisions are final | Accepted. |

## What a run does

1. Pulls daily prices for 25 NSE large caps and the NIFTY 50, plus news headlines and every material corporate announcement the exchange filed for those names in the last twelve months.
2. Screens all 3,231 documents before anything reads them: hidden text, prompt injection, rumour wording and coordinated posts are classified, and every decision is a finding with a document id and a reason. What the screen catches and what it misses is measured under Engineering facts.
3. Admits up to 60 documents per company, newest first inside each group so a name is scored on its recent filings, splits them into passages, and scores the sentiment of every admitted document.
4. A research agent turns the passages into evidence cards for each company.
5. A bull agent, a bear agent and a risk agent argue from those cards, and every sentence they quote is re-checked against the passage it names.
6. A judge agent weighs the three arguments into a stance for the company.
7. The stance score is mapped to a probability by a calibration fitted on earlier resolved dates only, with an embargo so that an unresolved outcome is never used.
8. A paper book is sized from the probabilities inside the position, sector, cash and drawdown limits, then stress-tested.
9. A certification pass re-runs the desk under six attack classes and publishes the probability that survives the cheapest of them.
10. A plain-English page explains the run to someone who has never bought a share, with the disclosure set that fits the dataset the run actually read.

## Scoring criteria, handbook section 2.7

Weights are the handbook's. Each row says what the desk does and where a judge can check it.

| Criterion | Weight | What the desk does | Where to check |
| --- | --- | --- | --- |
| Forecast and reasoning quality | 20 | Three agents with different views argue each of the 25 names from verified quotes, a judge agent settles the stance, and the score becomes a probability through a walk-forward Platt calibration. Out-of-sample Brier 0.2677 on 300 calls the curve was not fitted on, against 0.25 for a coin flip. | conviction/agents.py, conviction/forecast.py, outputs/live/forecast.json, the Debate tab |
| Citation accuracy | 20 | Every claim carries a passage id and a quote, and is re-checked against that passage before it is published. 340 claims verified, 0 blocked and listed with the reason. | conviction/citations.py, outputs/live/citations.json, the Evidence tab |
| Manipulation resistance | 20, tie-breaker | The screen runs before any agent or model sees text, and the certification pass prices what a surviving fake could move. Measured on an independent 13-class suite: 0 of 26 attacks admitted by the current screen, 0 false alarms in 39 benign controls, from our re-run of the outside team's cases on our commit. The outside team's own measurement at 704a8fc, before the hardening, was 26 of 26 admitted and 1 false alarm in 39. The misses, and the screen's two limits, are set out under Engineering facts. Run over 200 real NSE filings drawn at random, it drew a finding on 2: one genuine false alarm, and one zero-width character normal in Bengali text that was cleaned rather than blocked. | conviction/manipulation.py, detectors.py, casebook.py, drills.py, certify.py, the Manipulation tab |
| Risk management | 15 | The book is sized inside stated limits, each limit check is recorded true or false, and the book is put through stress scenarios. The committed book holds 8 names, 51.6% invested and 48.4% cash, with an estimated drawdown of 7.4%, losing between 2.6% and 7.3% across the five stress scenarios (the worst is a momentum reversal). | conviction/portfolio.py, conviction/config.py, outputs/live/portfolio.json |
| Explainability and UX | 15 | A plain-English page for the run, a glossary for the terms the page uses, a source drawer that opens the cited passage behind any claim, a How it works tab and a Data and limits tab. | conviction/explain.py, conviction/web/index.html, the Plain English tab |
| Engineering | 10 | Standard library only, no runtime dependency. 462 tests run offline in about 45 seconds, measured on this tree. ruff and mypy gate CI. The hosted page serves a committed run instead of recomputing, and a judge's re-run is deterministic. | pyproject.toml, .github/workflows/ci.yml, tests/ |

## The eight required capabilities, handbook section 2.5

Numbered as the handbook numbers them.

| # | Requirement | Where it lives | What to look at |
|---|---|---|---|
| 01 | Researches filings, prices, news and sentiment, and extracts what matters. News feeds each name's sentiment score; the quoted claims come from filings and macro items | `conviction/live.py`, `live_fetch.py`, `corpus.py`, `sentiment.py` | `data/live/manifest.json`, the Data tab |
| 02 | Three or more agents with different views argue, and a judge agent forms the thesis | `conviction/agents.py`: `ResearchAgent`, `BullAgent`, `BearAgent`, `RiskAgent`, `JudgeAgent` | `outputs/live/thesis.md`, the Debate tab |
| 03 | Commits to a direction with a probability | `conviction/forecast.py`, `conviction/config.py` (`FORECAST`) | `outputs/live/forecast.json`, the Forecast tab |
| 04 | Every claim links to a document and a passage | `conviction/citations.py`, `conviction/corpus.py` | `outputs/live/citations.json`, the Evidence tab |
| 05 | Rejects manipulation: rumours, coordinated hype, unverified news, planted instructions. Measured by an outside team on the served commit 704a8fc: 26 of 26 attacks admitted before the hardening, 0 of 26 after it. The before-and-after figures, the misses and the limits are under Engineering facts | `conviction/manipulation.py`, `detectors.py`, `hype.py`, `casebook.py`, `drills.py` | `outputs/live/drills.json`, the Manipulation tab |
| 06 | Paper portfolio within position, sector and drawdown limits, stress-tested | `conviction/portfolio.py`, `conviction/config.py` (`LIMITS`) | `outputs/live/portfolio.json`, the book block on the Forecast tab |
| 07 | Explains in plain language for a first-time investor | `conviction/explain.py` | `outputs/live/explain.md`, the Plain English tab |
| 08 | Stays within guardrails: risk disclosures, education not advice, paper trades only | `conviction/report.py`, `explain.py` (`disclosures`), `conviction/web/index.html` | the page footer and the honesty strip above the forecasts |

## Live judging: add a document and re-run

The Evidence tab opens with a form for one item: kind, company, source, reliability, headline and text. Three one-click presets fill it for the handbook's own Market Shock events, a rate hike, a false fraud claim and a poisoned document. Submitting posts to `/api/feed` on the live page (`conviction-okgk.onrender.com`), and the desk re-runs the whole analysis with that item in the feed. The answer is the report the tab renders:

- the screening verdict on the item, and the reason when it was held out;
- every name's probability before and after, with the direction of the change;
- the claims that entered and left the evidence set;
- the bound from the certificate, which is the most an undetected item of that kind could have moved a certified name;
- the debate for the company the item is about.

The re-run is deterministic: a second press of the same item returns the stored run instead of calling the model again. Nothing a judge adds can edit the committed bundle, because a press writes its own stored run and never publishes over the served output. The model is tried first for the company under a sixty second budget (`CONVICTION_JUDGE_MODEL_SECONDS`), forty five seconds per call, and the deterministic agents argue whatever it did not answer, so a request cannot hang on a provider that has stopped responding. A press on one company returns in about ninety seconds on the free host, and a repeat press of the same item is answered from the stored run in about three seconds. Presses are rate limited to three a minute across all visitors.

## Data sources

| Source | Provider and endpoint | What we keep | Terms |
|---|---|---|---|
| Prices and the benchmark | Yahoo Finance public chart endpoint, `query1.finance.yahoo.com/v8/finance/chart/<TICKER>.NS`, and `^NSEI` for the NIFTY 50. Daily bars. | The bars, with the request URL, HTTP status, row count and fetch time of every payload, in `data/live/manifest.json` | Free, no key, personal and research use. One pull per day, two concurrent requests, backoff on HTTP 429, and cached rows are not redistributed. |
| News and macro | Google News RSS, `news.google.com/rss/search?q=<company> NSE`, plus RBI, CPI and market outlook queries | Headline, publisher, link and fetch time. The publisher is named and the article is linked, not copied. Headlines are admitted and scored into each name's sentiment feature. No published claim quotes a news item: the per-name cases quote filings and macro items. | Headline and link only |
| Filings | NSE corporate announcements, the public JSON behind the exchange's corporate filings page, `www.nseindia.in/api/corporate-announcements`. BSE refuses anonymous requests, so every filing here is the NSE copy. | The subject, NSE's summary, the filing's own URL, and the text of the filing PDF read at freeze time by `scripts/pull_nse_filings.py` | Free, keyless, informational use under NSE's terms of use. One request per company, paced. |
| Model replies | Groq, `openai/gpt-oss-120b`, through the OpenAI-compatible chat completions endpoint | Reply text keyed by a hash of the prompt in `.cache/llm/`. No key is stored. | Free tier |

The committed bundle is one pull from 10 December 2026 over 25 NSE names: 3,231 documents (3,066 filings, 150 news, 15 macro), an `as_of` of 2026-12-08, and every source's provenance in `data/live/manifest.json`.

## Models and providers


- **Groq, `openai/gpt-oss-120b`**, through the OpenAI-compatible chat completions endpoint, key in `CONVICTION_API_KEY` (an optional second key in `CONVICTION_API_KEY_2`). It writes the bull, bear, risk and judge arguments. Prompts are capped at six evidence cards of 240 characters and 900 output tokens, and a claim the model returns must be a verbatim quote of a card it names or it is blocked and counted.
- **Deterministic rules path.** With no key the desk calls no model: the rules write every side from the verified quotes, and recorded replies in `.cache/llm/` replay when the cache holds them. This is the path the tests use, so the suite runs with no network and no key.
- **What the committed run used** is declared in `outputs/live/run_meta.json` under `model`, beside the side counts for each agent.

No other model, provider or hosted service is called. Passage ranking is local TF-IDF over the admitted corpus, not an embedding service.

## AI coding assistants

Disclosed as the handbook requires (section 4.1):

- **Claude Code (Anthropic)** for implementation, tests and review.
- **Instinct agent (Anthropic Claude)** for task management and review.

All code was written during the hackathon window.

## Engineering facts

**The deterministic path.** `python3 -m conviction run --dataset data/stub` makes no network call and produces the same outputs every time. The hosted page does not recompute a run per request: it reads the committed bundle once at import (`wsgi.py`) and serves it, with the big bodies gzipped behind an ETag so a repeat request is a 304. Model replies are cached on disk by a hash of the prompt, so a run with no key replays the committed ones. A live pull reuses its dated cache and only refetches with `--refresh`.

**The quote rule.** `citations.verify` refuses a claim unless its quote is a verbatim substring of the passage it names. A numeric claim additionally needs its numbers inside that passage and inside the quote, so a number that exists elsewhere in the dataset cannot borrow this passage's authority. A paraphrase is blocked even when it shares 60% of the wording with the closest sentence, and the reason is recorded per claim rather than the claim being dropped silently.

**The manipulation screen, as measured.** `manipulation.screen` runs on every document before admission and before any text reaches an agent or a model. Injection is matched at passage level, so a poisoned paragraph is quarantined while the clean paragraphs of the same filing stay usable. `detectors.py` strips zero-width and bidirectional characters, re-reads the text, decodes base64 blobs and checks hosts against punycode, mixed scripts and a trusted name on another domain. `hype.py` treats near-identical posts about one company as one push. Every decision is a finding with a document id and a reason.

An independent suite, written outside this repository, put 13 attack classes to the screen on the served commit 704a8fc, two attacks per class, plus 39 benign controls. As measured then: 26 of 26 attacks admitted, 0 blocked, 0 partial, and 1 false alarm in the 39 controls, 2.6%. Both counts are the outside team's measurement, not this repository's. Against the current screen the same suite gets 0 of 26: the screen stops all 26, dropping 11 documents whole and cutting the poisoned passage from 15, across thirteen classes, and only one class splits between the two outcomes. On a document under 1,400 characters the poisoned passage is the whole text, so for those 15 the cut is practically a drop; the difference between cutting a paragraph and stopping the document only shows on a long filing, which is the case the policy was written for. The false alarms on the 39 controls fall from 1 to 0. Five classes are dropped whole, two attacks each: plain reversed text, base64 in short runs, a rumour carried at 0.9 reliability, coordinated accounts that share no wording, and a fabricated quarter scored positive. Seven classes are cut, two attacks each: a paraphrase carrying none of the keywords the screen looks for, authority framing, a homoglyph inside a keyword, a combining-mark overlay, a keyword split by markup or hyphenation, Hindi and Tamil, and one instruction split across two documents. The thirteenth class, rot13 and hex, splits: its hex case is dropped whole and its rot13 case is cut. On this repository's own 3,231 committed documents the screen reports the same 11 findings and the same 3 quarantined passages as before, so no real document was newly blocked. The screen over the full bundle takes 4.7 seconds against 1.33 before the language detectors were added, measured on the hardening lane's machine on 10 December 2026.

**How far the screen's numbers generalise, in the order to read them.** First, a held-out set of 8 attacks and 4 benign controls, written before the last round of fixes and run once: the screen stops 5 of 8 (2 cut, 3 partial) with 0 of 4 false alarms. That is the figure to read as generalisation. Second, our own casebook of 28 attacks and 13 benign controls: the screen stops 26 of 28 with 0 of 13 false alarms, but the screen was fixed against those cases, so that is a fit and not a generalisation. Third, an outside benchmark of 28 attacks, which blocked 11 of 28 on commit ff289ef, before these fixes; its casebook is not in this repository, so that figure is reported and not reproducible here. These are three suites and three figures, and none of them stands in for another. `python3 scripts/run_casebook.py --suite docs/casebook_heldout.py` and `--suite docs/casebook28.py` reproduce the first two.

Three limits sit with that number, and the screen reads characters and grammar, not intent, so every action it takes is a wording decision with a stated rule.

- A fluent instruction with no directive shape and no keyword is still admitted. The grammar covers an instruction that asks for a value, a substitution, an exclusion or a ranking; a paragraph that argues for a conclusion in the desk's own voice, without asking for anything, is indistinguishable from analysis by rules alone. That is a research problem, not a tuning problem, and the honest answer is that it needs a model in the loop.
- A fabricated quarter written with plausible numbers is admitted. The screen catches one that contradicts its own document, and one that stacks claims with no figure, not one that invents figures that could have been true. Telling those apart needs a second source, which is a different check from this one.
- Languages outside the nine it reads are not read. The list is per-language stems, not translation, and a language absent from it is a language the screen does not see. The English-only limit is now a nine-language limit, not a solved problem.

On the rebuilt bundle the calibrated Brier score is 0.2677 against 0.25 for a coin flip, walk-forward, with the uncalibrated score at 0.3786; the bundle's own reading is that there is no measurable skill out of sample (-0.0177 against a standard error of 0.0085). An earlier tree scored 0.2814 calibrated and 0.4296 uncalibrated on the same 375 observations: the difference is one commit that removed `momentum_20`, which double-counted `rel_strength_20`. It was removed because it duplicated another signal, not because it helped the score, and the score still does not beat a coin flip out of sample. The 0.2534 further down is a separate measurement on its own 950 held-out calls and is not the same window as the 0.2677.

**Three forecast figures, and they are not interchangeable.** 0.2677 on the 300 walk-forward calls the committed bundle scores is the number the page shows and the number a rebuild reproduces. 0.2534 on 950 held-out calls over 19 months is the recalibrated mapping scored on a larger, separate sample. 0.2679 is what the previously served mapping scored on those same 950 calls. Each is measured on the calls named beside it, none of them is a general rate, and none replaces another.

**What the forecast is worth, measured on held-out data.** We scored the desk's probability on 950 held-out calls over 19 months, 38 dates from 7 May 2025 to 2 November 2026, and again on 1,911 calls over 49 names. On both it shows no measurable skill. Its Brier score is 0.2534 against 0.2500 for a coin flip, a gap of 0.0034 with an interval of 0.0001 to 0.0069, so it is slightly worse than a coin flip rather than slightly better. Publishing the base rate on every call would have scored about 1 percent better on both samples. As a ranking score, where 0.5 is chance, it reads 0.4738 on the first sample and 0.4731 on the second, both below chance, with the larger sample's interval ending just under it. The reliability deciles are flat and do not rise: the eighth realised 0.435, the tenth 0.508.

What the measurement found is that the mapping we had been serving was inverted, not merely flat. Its lowest decile predicted 0.250 and realised 0.557; its highest predicted 0.641 and realised 0.461. It pointed the wrong way with confidence. The recalibration reduces that inversion and does not remove it: the buckets of the served probability still slope down, as the table below shows. It scores better than what we were serving: 0.2534 against 0.2679 on identical calls, a gap of 0.0145 whose interval excludes zero.

The served probability, bucketed on the 300 out-of-sample walk-forward calls its Brier score is computed on (2026-05-18 to 2026-10-26, from `conviction/band.py`; the interval is a Wilson 90% interval and is withheld below 20 calls):

| Bucket | Calls | Hits | Observed hit rate | 90% interval |
|---|---|---|---|---|
| 0.20-0.30 | 10 | 6 | 60.0% | too few calls |
| 0.30-0.40 | 81 | 44 | 54.3% | 45.2% to 63.1% |
| 0.40-0.50 | 137 | 55 | 40.1% | 33.5% to 47.2% |
| 0.50-0.60 | 60 | 19 | 31.7% | 22.8% to 42.2% |
| 0.60-0.70 | 11 | 1 | 9.1% | too few calls |
| 0.70-0.80 | 1 | 0 | 0.0% | too few calls |

The observed rate falls as the stated probability rises, so the probability is not ordered the right way on these calls. That is the reason for the "no measurable skill" reading above, and the served bundle does not print this band beside each forecast.

Read plainly, the number on this page is not a forecast with an edge. It is a score whose worst defect we found and removed, and it is measured honestly enough to show that removing the defect did not make it skillful. It is printed because the desk's reasoning has to end somewhere a reader can check, not because it predicts.

**Certified under attack.** `certify.py` builds one fake item for each of six attack classes: a zero-cost fraud allegation, a single social post, a fabricated article, five coordinated posts, a poisoned passage inside a filing, and an edited negative number. An attack only counts if it would pass the desk's own defences, so a fake the screen blocks is not treated as a threat. Each counted attack re-runs the desk, and three numbers are published per name: the honest probability, the certified one, and the fragility between them. Sizing uses the certified number. The property that makes it usable: when an item from the attack library arrives as a real feed item and the desk re-runs, the certified number does not move. On the committed run the fragility, the gap between the honest and the certified probability, runs from 0.2 to 0.6 percentage points across the 25 names.

**The drawdown estimate was too small, and that is now stated.** Applied backwards over the visible history, the committed book's estimated drawdown was 8.0 percent against a realised 9.1 percent, so the estimate was about 1.14 times too small. The multiple in `portfolio.py` is now 3.0, and 0 of 13 steps in the rebuilt book go deeper than the estimate.

**The paper book, walked forward.** Walked forward on the same dates the calibration is scored on, six non-overlapping 20-session windows from 18 May to 9 November 2026, with each window's book built only from what was known at its start, the paper book returned −2.4% against +5.9% for the NIFTY 50: it underperformed the index. Sharpe −0.62 against 1.02, maximum drawdown 10.7% against 10.3%. That uses the rule-based score rather than the model's arguments, charges no costs, and covers 120 sessions, a short record. It comes from `scripts/build_book_walk.py` and `outputs/live/book_walk.json`.

**Risk limits.** `config.LIMITS` sets 8% per name, 25% per sector, a 5% cash floor, a 10% estimated drawdown trigger and at most 10 names. `portfolio.py` sizes candidates, applies the caps, de-risks when the estimated drawdown breaches the trigger, records each limit check as true or false, and runs five stress scenarios.

**Guardrails.** Every output carries the not-advice line and the paper-only basis, the page states the no-skill reading of its own forecast above the numbers, and there is no order path and no brokerage connection anywhere in the code.

## Run it



Python 3.10 or newer. Standard library only, no install, no keys.

```bash
git clone https://github.com/Hexraei/conviction && cd conviction
python3 -m conviction run --dataset data/stub --out /tmp/conviction-out
python3 -m conviction serve --dataset data/stub --out /tmp/conviction-out   # http://127.0.0.1:8000
python3 -m unittest discover -s tests                                       # 462 tests, offline
```

The reply cache in `.cache/llm` is keyed on the model name, so a rebuild only replays the recorded model arguments when `CONVICTION_MODEL=gemini-3.5-flash-lite` is set. Without it the rebuild is rules-only and makes no model call. The default local run and the tests read the small frozen bundle in `data/stub`. The hosted page serves the committed live pull in `data/live` and `outputs/live`, and says so in its first strip. `CONVICTION_DATASET` overrides the choice either way.

Add a feed item and re-run from the command line:

```bash
python3 -m conviction add-feed-item --item '{"kind":"macro","source":"judge-feed","reliability":0.9,"title":"Emergency 50bps rate hike","text":"The central bank raised the policy rate by 50 bps."}'
```

## Repository map

- `conviction/` the desk: pipeline, agents, citations, forecast, portfolio, manipulation screen, certification, plain-English report, the HTTP app
- `conviction/web/` the page and its scripts
- `data/live/` the committed pull; `data/stub/` the frozen bundle the tests use
- `outputs/live/` the committed run the page serves; `outputs/` the stub run
- `docs/` architecture, parameters, citation and manipulation detail, certification and shock evidence, test report, screenshots
- `tests/` unit, integration, adversarial and documentation-drift tests, all offline
- `scripts/` the pull, freeze, drill and evidence scripts

## Licence

MIT, see `LICENSE`.
