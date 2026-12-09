# Conviction

Team Olympus · promptwaves × jsmyn.labs · 9–10 December 2026 · problem: "Signal in the noise"

**Educational tool, not financial advice.** Conviction shows how a research process can work. It does not tell you
what to buy or sell. The portfolio is paper only: no broker, no orders, no real money.

## What Conviction is

Conviction is a small program that studies Indian stocks the way a careful analyst would. It reads prices and news,
makes a bull case, a bear case and a risk case for each company, and then a judge picks a side. It gives each company
a probability that it will beat the market index over the next 20 trading days. It builds a paper portfolio that stays
inside fixed risk limits. One rule sits under all of it: a claim only appears in the output if it is an exact quote
from a source we can point to. Claims that fail that check are blocked and counted. Rumours and hidden instructions
planted in the text are caught before any agent reads them.

## The numbers

All of these come from the demo run on the stub dataset (`data/stub`, 12 companies). They are not results on the real
market. [`docs/PROOF.md`](docs/PROOF.md) gives the command that produces each one.

| What | Number |
|---|---|
| Tests | 37, all passing |
| Claims verified (each is an exact quote) | 115 |
| Claims blocked | 0 |
| Brier score, calibrated (180 resolved calls) | 0.2545 |
| Brier score, uncalibrated | 0.3347 |
| Brier score, coin flip (always say 50%) | 0.25 |
| Largest single stock | 8% of the portfolio |
| Largest sector | 25% of the portfolio |
| Minimum cash | 5% of the portfolio |
| Drawdown trigger | 10% (if the estimated loss passes this, the portfolio shrinks) |
| Run time | about 0.3 seconds for the pipeline, about 2 seconds for the tests |
| Python | 3.10 or newer, standard library only. The Brier numbers were computed on 3.10.12. |

How to read Brier: lower is better, and 0.25 is what you get by always guessing 50%. Our calibrated score is a little
worse than a coin flip on the past data (0.2545 against 0.25). The committed numbers were computed on Python 3.10.12; the deployed demo runs 3.12.3, where the same tree gives 0.2538 and 0.3298, a 0.0007 difference between interpreters with the same conclusion (see PROOF). The program reports this openly instead of hiding it.
Calibration still helps a lot over the raw score, which is 0.3347.

## Data sources

| What | Where it comes from | Notes |
|---|---|---|
| Prices and volumes | Yahoo Finance public chart endpoint (same data the `yfinance` library uses) | Free, no key. Two years of daily data per ticker. Cached in `data/cache/live/<date>/`. |
| Market index | Yahoo Finance, `^NSEI` (NIFTY 50) | Daily closes. |
| News and macro events | Google News RSS | Headline, publisher and link only. The article body is never copied. |
| Demo data | `data/stub`, made by `scripts/make_stub_dataset.py` with a fixed seed | 12 made-up companies, 300 sessions, including planted rumours and one poisoned document. Works offline. |

Not connected: filings (NSE and BSE block anonymous access) and social media. The program says so in
`outputs/run_meta.json`. Every cited quote carries its source link and fetch time in `outputs/citations.json`.

## Run it in under five minutes

You need Python 3.10 or newer. There is nothing to install and no API key.

```bash
git clone https://github.com/Hexraei/conviction.git
cd conviction
python3 -m unittest discover -s tests                         # 37 tests, about 2 seconds
python3 -m conviction run --dataset data/stub --out outputs   # the whole desk, under 1 second
python3 -m conviction serve --dataset data/stub --out outputs # web page at http://127.0.0.1:8000
```

Results land in `outputs/`. `./run.sh` does the tests and the run in one go. To use live data instead of the stub,
replace `data/stub` with `live`. To test the desk yourself, add a news item on the web page and re-run.

## Requirements and where they live in the code

| # | Requirement (handbook wording) | Code | Where to check it |
|---|---|---|---|
| 1 | Researches: reads filings, prices, news and sentiment | `conviction/adapter.py`, `conviction/agents.py` | `outputs/citations.json` (every card it kept, with its source) |
| 2 | Debates: 3+ agents with different views, a judge agent forms the thesis | `conviction/agents.py` | `outputs/thesis.md` (bull, bear, risk, judge per company) |
| 3 | Commits to a forecast: a direction with a probability | `conviction/forecast.py` | `outputs/forecast.json` (probability, resolution rule, horizon per company) |
| 4 | Cites everything: each claim links to a document and passage | `conviction/citations.py` | `outputs/citations.json` (verified and blocked counts, spans and quotes) |
| 5 | Rejects manipulation: rumours, coordinated hype, hidden instructions | `conviction/manipulation.py` | `outputs/manipulation_report.json` |
| 6 | Manages risk: paper portfolio inside position, sector and drawdown limits, stress-tested | `conviction/portfolio.py`, limits in `conviction/config.py` | `outputs/portfolio.json` (`limit_checks`, `stress_tests`) |
| 7 | Explains simply: plain language for a first-time investor | `conviction/explain.py` | `outputs/explain.md` (plain summary, what could make this wrong, disclosures, Hindi summary) |
| 8 | Stays within guardrails: education not advice, risk disclosures, paper trades only | `conviction/explain.py`, `conviction/config.py` | `outputs/explain.md` disclosures; no broker, order or live-trade code anywhere in the package |

One rule sits outside those eight: judges add an item to the feed and the desk re-runs live. That is
`conviction/server.py` and `conviction/cli.py` (`add-feed-item`), and the web page form exercises it.

## AI assistants and models

- **Model used when the program runs: none.** The default engine is plain code. It makes no network calls to a model
  and gives the same output every time.
- **Optional models:** you can switch on OpenAI `gpt-4o-mini`, Anthropic `claude-sonnet`, or a local Ollama model with
  `CONVICTION_PROVIDER`. They only reword arguments from evidence they are handed. Any sentence they write still has to
  pass the quote check or it is dropped. The shipped outputs did not use them.
- **AI assistants used to build this:** Claude Code (Anthropic) and the Instinct agent (Anthropic Claude), for
  scaffolding, review and documentation. The same list is in `outputs/run_meta.json` under `providers`.

## Education, not advice

Conviction is for learning. Its probabilities are estimates from a short history and can be wrong. Nothing here is a
recommendation to buy or sell any security. Past patterns do not promise future results.
