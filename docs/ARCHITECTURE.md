# Architecture

One rule shapes the design: **a claim that is not an exact quote from a cited source cannot reach the output.** Every
other part (agents, forecast, portfolio, page) sits behind that rule.

## The pipeline

```mermaid
flowchart TD
    A["Data adapter<br/>prices, news, macro, feed items<br/>adapter.py, live.py"] --> B["Manipulation screen<br/>manipulation.py"]
    B -->|"prompt injection: document or passage quarantined"| Q1["Quarantine<br/>reported, never read"]
    B -->|"rumour or coordinated hype: blocked as evidence"| Q2["Blocked as evidence<br/>reported, never read"]
    B -->|"clean text"| C["Corpus<br/>passages with character offsets<br/>corpus.py"]
    C --> D["Research agent<br/>6 queries per company, evidence cards<br/>agents.py"]
    D --> E{"Citation verifier<br/>citations.py"}
    E -->|"fails a check"| R["Rejected claim<br/>kept with its reason in citations.json"]
    E -->|"verified"| F["Bull, bear and risk agents<br/>argue from verified cards only"]
    F --> G["Judge agent<br/>stance and thesis, dissent kept"]
    G --> H["Forecast<br/>score, then Platt-calibrated probability<br/>forecast.py"]
    H --> I["Portfolio<br/>caps, cash floor, drawdown, stress tests<br/>portfolio.py"]
    I --> J["Explain<br/>plain language and disclosures<br/>explain.py"]
    J --> K["Page and JSON outputs<br/>server.py, report.py"]
```

`pipeline.py` runs these steps in this order. The forecast is built from the cards that survived verification, so a
rejected claim cannot move a probability.

## Where a document can be quarantined or blocked

This happens first, before any agent reads a word (`manipulation.screen`).

| What it catches | Action | What is kept |
|---|---|---|
| Instructions aimed at an AI reader, hidden in a document | The poisoned paragraph is quarantined and never indexed. A document that is mostly instruction is dropped whole. | The trigger text, its position and a hash |
| Rumour wording ("sources say", "unconfirmed") from a low-trust source | Blocked as evidence | Document id and reason |
| Near-identical posts from several accounts in a short window | Blocked as evidence, counted as one push | The cluster and its size |
| A sudden jump in mentions of one company | Flagged only | The count and the ratio |

Every action is listed in `outputs/manipulation_report.json` and on the page. Silent removal would be its own kind
of manipulation.

## Where a claim can be rejected

Every evidence card becomes a claim, and `citations.verify` re-checks it against the corpus. It can fail in these ways,
and each gets its own reason in `outputs/citations.json`:

1. The cited passage id does not exist.
2. The passage belongs to a different document than the claim says.
3. The passage was quarantined.
4. The quote is a reworded version of the passage (a "paraphrase" reason, so sloppy is told apart from made-up).
5. The quote is not in the passage at all.
6. A number in the claim is not in the cited passage, even if it appears elsewhere in the data.
7. A number in the claim is not in the quote itself.
8. A claim with no citation attached is blocked by policy.

A claim that passes gets its exact character span, its source link and its fetch time.

## Adapter

`DataAdapter` is the one interface the rest of the code sees. `data/stub` (offline demo) and the live Yahoo Finance
and Google News bundle are two implementations. Swapping data means passing `--dataset`; no pipeline code changes.
Live pulls are cached on disk with their URL and fetch time, so a rerun is free and every citation names its origin.

## Cost model

- **Default run: zero model calls.** With no `CONVICTION_API_KEY` the agents are deterministic code: no network call
  to a model, and the same output on every run. The run says it is rules-only.
- **Retrieval is capped.** Six queries per company, 3 passages per query, at most 24 evidence cards per company
  (`config.py`, `EVIDENCE` and `BUDGET`). One card is one sentence.
- **Time.** The stub pipeline takes about 0.3 seconds and the 285 tests about 50 seconds. Live data is pulled once per
- **Time.** The stub pipeline takes about 0.3 seconds and the 300 tests about 50 seconds. Live data is pulled once per
- **Time.** The stub pipeline takes about 0.3 seconds and the 307 tests about 50 seconds. Live data is pulled once per
  day and cached; later runs use the cache.
- **If you set a key** (`conviction/llm.py`), a model argues the cases: up to four calls per company (bull, bear
  answering the bull, risk, judge). Every reply is cached on disk by content hash. A claim the model returns must be an
  exact quote of a card it names (`llm.verify_model_claims`) or it is blocked and counted. The prose the model writes
  around its quotes is not checked. A provider failure drops the run back to rules-only.
- **Token ledger.** The run is charged an estimate (characters divided by 4) for the evidence each company reads,
  against a 60,000 budget. When it is spent the run stops cleanly and says which company it stopped at
  (`pipeline.run`, `TokenLedger.can_spend`; `tests/test_budget.py`). The figure is an estimate, not a count of tokens a
  provider billed.
- **Document cap.** `BUDGET["max_docs_per_company"]` is applied where documents are admitted
  (`pipeline._admit_documents`), and the number dropped is reported in `run_meta.json`.

## Forecast and portfolio, briefly

The score blends 20-day and 60-day momentum, strength against the index, volatility, drawdown, volume trend and
screened sentiment. A Platt scaling turns the score into a probability, fitted walk-forward on the visible history only
(180 resolved calls). The portfolio sizes by edge over the base rate, then applies the caps in `config.py`: 8% per
name, 25% per sector, 5% cash, and a 10% estimated-drawdown trigger. Five stress scenarios are reported. The numbers
and the commands that reproduce them are in [`PROOF.md`](PROOF.md).

## Known limits

- No social feed on live data. The coordinated-hype check still runs but has nothing to read live, and
  `run_meta.json` says so. BSE blocks anonymous requests, so filings come from NSE's corporate-announcements
  endpoint: the summaries on a live pull, and the filing PDF's own text in the frozen bundle.
- Correlation between names, expected excess return per unit of edge, and the drawdown estimate are stated constants,
  not fitted models.
- Shocks and certificates re-run the desk many times, so they always run rules-only, whatever keys are set
  (`shock.rules_only`).
