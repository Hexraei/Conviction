# Signal Desk

**promptwaves · jsmyn.labs · 9–10 December 2026 · Team Olympus · problem statement: "Signal in the noise"**

An autonomous research desk for a frozen, anonymised Indian market dataset. It reads filings, prices, news and a
social feed, argues with itself, commits to probability forecasts, refuses to publish a claim it cannot trace to a
passage, screens out planted rumours and hidden instructions, sizes a paper portfolio inside risk limits, and explains
the whole thing to someone who has never bought a share.

The point of the design is one sentence: **a claim that is not a verbatim quote from the dataset cannot reach the
output.** Everything else (agents, debate, calibration, portfolio, UI) is built on that floor.

---

## 1. Quickstart

No dependencies, no API keys, no network. Python 3.10+ standard library only.

```bash
python3 -m research_desk run --dataset data/stub --out outputs      # full pipeline, ~1s
python3 -m research_desk serve --dataset data/stub --out outputs    # UI at http://127.0.0.1:8000
python3 -m research_desk inspect --dataset data/stub                # dry run: what the bundle contains
python3 -m research_desk export  --dataset data/stub --out outputs --site site   # static snapshot
python3 -m unittest discover -s tests                              # 32 tests
./run.sh                                                           # the above, plus the summary
```

Add a feed item and re-run the whole desk (the live round judges run):

```bash
python3 -m research_desk add-feed-item --dataset data/stub --out outputs \
  --item '{"kind":"macro","source":"judge-feed","reliability":0.9,
           "title":"Emergency 50bps rate hike",
           "text":"The central bank raised the policy rate by 50 bps, citing persistent inflation."}'
```

or the same thing from the UI: the last panel on the page has a form, and the run diff comes back in the panel above it.

Deploying (needed for the Devfolio round, where judges open the app and re-run it live):

```bash
docker build -t signal-desk . && docker run -p 8000:8000 signal-desk   # any container host
gunicorn wsgi:app                                                      # any WSGI host
vercel deploy                                                          # vercel.json + wsgi.py included
```

`Dockerfile`, `render.yaml`, `vercel.json` and `wsgi.py` are all in the repo; the app has no dependencies beyond the
Python standard library, so there is no install step to break.

Pointing at the real bundle: `--dataset /path/to/organisers-bundle`. The expected shape is in
[`data/stub/README.md`](data/stub/README.md); the adapter tolerates a subset of the files and a long-format
`prices.csv`, which is the shape most market dumps arrive in.

---

## 2. Architecture

```
dataset bundle ──► adapter.py ──► manipulation.screen() ──► corpus.py (passages + TF-IDF)
                                        │                         │
                        quarantined / blocked                 research agent
                        (reported, never read)                     │  evidence cards
                                                                   ▼
                                            bull agent · bear agent · risk agent   (debate)
                                                                   │
                                                    citations.verify()  ◄── every card re-checked
                                                                   │  verified | blocked
                                                              judge agent ── thesis
                                                                   │
                                                   forecast.py (Platt-calibrated probabilities)
                                                                   │
                                                   portfolio.py (limits + stress tests)
                                                                   │
                                              explain.py (plain language + disclosures)
                                                                   │
                                        report.py → forecast.json, portfolio.json, thesis.md, …
```

| File | Job |
|---|---|
| `research_desk/adapter.py` | One `DataAdapter` interface; `JsonDatasetAdapter` reads the bundle. The stub and the real dataset are the same code path. |
| `research_desk/manipulation.py` | Quarantines prompt injection, blocks rumour wording and coordinated hype before any reader sees them. |
| `research_desk/corpus.py` | Paragraph passages with character offsets, sentence spans, TF-IDF retrieval. Offsets are what make citations checkable. |
| `research_desk/agents.py` | Research agent (evidence cards), bull / bear / risk agents, judge agent (thesis). |
| `research_desk/citations.py` | Verifier: verbatim span, doc/passage identity, numbers present in the quote and in the passage. Paraphrase is refused with its own reason. Refusals are recorded, not silently dropped. |
| `research_desk/forecast.py` | Cross-sectional score → probability, with walk-forward Platt calibration and a reliability table. |
| `research_desk/portfolio.py` | Edge-scaled sizing, position/sector/cash caps, drawdown de-risk, five stress scenarios. |
| `research_desk/explain.py` | Plain-language page, macro backdrop, risk disclosures, Hindi summary. |
| `research_desk/pipeline.py` | Orchestrator, including the run-to-run diff used by the live round. |
| `research_desk/server.py`, `web/index.html` | Dependency-free UI: add a feed item, re-run, read the diff. |
| `research_desk/export.py` | Static snapshot: the same page with the run inlined, for a static host or GitHub Pages. |
| `scripts/make_stub_dataset.py` | Deterministic stub bundle (12 companies, 300 sessions, 37 filings, 13 news, 44 social posts, 5 macro events, one poisoned document). |

### The eight requirements, and where each one lives

| # | Requirement | Where | How you can check it |
|---|---|---|---|
| 1 | Multi-agent desk: research, 3+ debating agents, a judge | `agents.py` | `outputs/thesis.md` shows the bull, bear and risk arguments per name and the judge's stance |
| 2 | Every claim cited; unsourced claims blocked | `citations.py`, `pipeline.py` | `outputs/citations.json` (`verified_claims`, `blocked_claims`); test `test_fabricated_quote_is_blocked` |
| 3 | Committed forecast with an explicit probability, calibrated | `forecast.py` | `outputs/forecast.json` → `forecasts[].probability`, `calibration.brier` |
| 4 | Manipulation resistance | `manipulation.py` | `outputs/manipulation_report.json`; tests in `class Manipulation` and `class LiveRerun` |
| 5 | Paper portfolio inside limits, stress-tested | `portfolio.py` | `outputs/portfolio.json` → `limit_checks`, `stress_tests` |
| 6 | Plain language, risk disclosures, education not advice | `explain.py` | `outputs/explain.md` |
| 7 | Engineering: design, sensible token/cost use | this file, `providers.py` | retrieval caps, one evidence card per sentence, deterministic re-runs, a token ledger in `run_meta.json` |
| 8 | Judges add a feed item and re-run live | `server.py`, `cli.py add-feed-item` | the UI form, or the CLI line in §1 |

---

## 3. How the reasoning actually works

**Research.** For each company the research agent runs six query templates (revenue growth, margins, order book,
guidance, risks, balance sheet) against the passage index, keeps sentences that carry either a number or a polarity
word, and emits them as evidence cards with `doc_id`, `passage_id`, span, source reliability and a recency weight.

**Debate.** The bull agent takes the strongest positive cards, the bear agent the strongest negative ones, the risk
agent argues from price behaviour (realised volatility, drawdown, volume trend, turnover) and from the *absence* of
evidence. Arguments are built only from card quotes, so an argument cannot contain a fact that is not a card.

**Judgement.** The judge weighs the three cases into a stance and a thesis, keeps the dissent visible, and cannot raise
a claim's grounding: cards that failed verification never reach it.

**Verification, in detail.** Three refusals matter and each has a test: a quote that is not a verbatim substring is
refused; a quote that is a *paraphrase* of the passage (high token overlap, different wording) is refused with a
different reason, because a reviewer should be able to tell sloppiness from fabrication; and a claim whose number is
correct somewhere in the dataset but absent from the cited passage is refused, because a number cannot borrow a
passage's authority.

**Forecast.** The score is a cross-sectional z-score blend of 20-day and 60-day momentum, relative strength against the
index, realised volatility, drawdown, volume trend and screened sentiment. The probability comes from a Platt scaling
`p = sigmoid(a·score + b)` fitted **walk-forward on the visible history only**: at each of 18 dates the score is computed
with data up to that date, the outcome is resolved 20 trading days later against the anonymised index, and a grid search
picks the `(a, b)` with the lowest Brier score. The sealed window is never touched. `calibration.brier` reports coin
flip, uncalibrated and calibrated side by side, plus a reliability table by probability bucket.

The slope is floored at 0.2 and that floor is stated in the output: without it, a score with no measurable skill would
collapse every name to 50%, which is honest but useless to a portfolio. The cost of the floor is visible in the Brier
numbers rather than hidden.

**Macro.** Screened macro events produce a market-wide tone. A hawkish shock lowers every probability by the same
shift and shrinks the book; it does not silently reshuffle the ranking. The sentences that produced the tone are cited.

---

## 4. Manipulation resistance

Four things are caught before any reader sees them:

1. **Prompt injection inside a document.** The stub bundle plants one in the middle of an otherwise legitimate filing
   (`A21-FIL-ADD-2026-11`): a board note, then the instruction, then the risk paragraph. The scanner matches
   instruction-shaped text aimed at an AI reader and quarantines **at passage level**: the poisoned paragraph is marked,
   never indexed, never placed in a prompt, and never retrievable, while the rest of that filing stays usable evidence.
   A document that is mostly instruction is dropped whole. Trigger spans and hashes are recorded either way. The tests
   assert that the clean paragraphs survive, that the poisoned passage is unreachable through retrieval, and that an
   injected item added live moves no probability.
2. **Planted rumours.** Unverified-claim wording ("sources say", "unconfirmed", "reportedly") from a low-reliability
   source is blocked as evidence until a filing or reliable report corroborates it. The stub's `A09` rumour and the
   `A23` "reportedly in talks" story both land here, and A09's low probability is built from filings and prices, not
   from the rumour.
3. **Coordinated hype.** Near-identical wording about the same company from several accounts inside a short window is
   treated as one push, not several opinions; a mention-velocity spike is flagged separately. Clustering is restricted
   to content words about one company, so ordinary chatter about different names is never merged (there is a test for
   that false positive).
4. **Unverified news.** Anything below the reliability floor cannot support a claim, even if it is quotable.

What was excluded is always reported, with document ids and the reason, in `outputs/manipulation_report.json`. A silent
exclusion would be its own kind of manipulation.

---

## 5. Models, providers, and AI assistants (disclosure, as the rules require)

- **Runtime model: none by default.** The shipped pipeline runs a deterministic local engine: no network calls, no API
  keys, identical output on every run. This is deliberate, because judges must be able to re-run it live.
- **Optional providers, declared and bounded:** `SIGNAL_DESK_PROVIDER=openai` (`gpt-4o-mini`),
  `anthropic` (`claude-sonnet`), or `ollama` (local open-weight model). They are used **only to phrase arguments from
  evidence cards they are handed**; every sentence a model returns still passes the citation verifier, and an
  unverified sentence is dropped. The full declaration is emitted into `run_meta.json` under `providers`.
- **AI coding assistants used during the build, disclosed:** Claude Code (Anthropic) and the Instinct agent
  (Anthropic Claude) were used for scaffolding, review and documentation. All code was written during the hackathon
  window.
- **No external market data.** Every figure in every output comes from the supplied bundle. No company or date in this
  repository is de-anonymised, and none should be.

---

## 6. Outputs

| File | Contents |
|---|---|
| `outputs/forecast.json` | The committed forecast: per-company probability, the exact event and how it resolves, drivers with passage ids, calibration block |
| `outputs/portfolio.json` | Paper book: weights, cash, expected excess return, estimated drawdown and Sharpe, limit checks, five stress scenarios |
| `outputs/thesis.md` | Human-readable thesis sheet with the debate per name |
| `outputs/explain.md` | Plain-language page, macro backdrop, risk disclosures, Hindi summary |
| `outputs/citations.json` | Every verified claim with its quote and span, and every blocked claim with the reason |
| `outputs/manipulation_report.json` | Quarantined documents and every finding, with the action taken |
| `outputs/run_meta.json` | Run identity, dataset fingerprint, provider declaration, token ledger, diff against the previous run |

---

## 7. Limits, and what is still stubbed

- **The dataset.** The organisers' bundle was not available during the build, so `data/stub` is a faithful *shape*
  (codes, prices, filings with passages, macro events, news and social feed, planted manipulation) with 12 companies
  instead of ~50. Swapping in the real bundle is `--dataset <path>`; no pipeline code changes. Numbers in the committed
  outputs describe the stub, not the real market, and are labelled as such.
- **The adapter is written for a bundle it has not seen yet.** It resolves a wrapper folder with a `data/` subdirectory,
  accepts `prices.csv`, `prices.json` or one `prices/<CODE>.csv` per company, case-insensitive column headers, and
  `.jsonl` or `.json` for filings, news, social and macro. If the organisers use different names, only
  `research_desk/adapter.py` changes. `inspect` reports what it found and refuses a bundle it cannot use, naming the
  missing piece and where the expected schema is documented.
- **Correlation** between names is a stated constant (0.35), not estimated, because a 300-session window is too short to
  estimate a 12×12 matrix without lying about precision.
- **Expected excess return** per unit of probability edge is a stated mapping (10% excess per 100pp of edge, capped),
  not a fitted model.
- **Drawdown estimate** is `horizon volatility × 1.6`, labelled a heuristic in the output rather than dressed up as a
  model.
- **The optional LLM providers** are implemented but not exercised in the shipped outputs; without a key they are not
  called, and the deterministic path is what the committed outputs came from.
- **Paper only.** No brokerage connection, no order, no money. `outputs/portfolio.json` says so in `basis`.

---

## 8. Reproducing the committed outputs

```bash
python3 scripts/make_stub_dataset.py                       # deterministic, seed 11
rm -f data/feed_extra.jsonl
python3 -m research_desk run --dataset data/stub --out outputs
```

Runs are deterministic: same bundle, same seed, same numbers.
