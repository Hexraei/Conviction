# Decisions

What we chose, what we left out, and what each choice cost. The reasons come from
[`docs/PARAMETERS.md`](docs/PARAMETERS.md) and the code. The "left out" column is the obvious alternative and why it
lost. It is not a record of meetings.

| Decision | Chosen | Left out | What it cost |
|---|---|---|---|
| Quote or nothing | A claim must be an exact quote from a passage, checked by code (`citations.py`) | Letting agents summarise sources | Fewer claims, and clumsier sentences. Paraphrases are refused even when they are right. |
| Rules first, model optional | Rule engines in Python by default; a model can argue the cases when a key is set (`conviction/llm.py`) | A language model for every agent, always on | Rules-only arguments read plainer than model prose. In return: no key, no network, the same output every run, and judges can re-run it live. With no key, or on any provider error, the desk falls back to rules-only. |
| Model behind the quote check | Every claim a model returns must be an exact quote of an evidence card it names, or it is blocked and counted | Letting a model assert facts, or trusting its prose | The prose a model writes around its quotes is not checked, only the quotes. Extra code for a path the committed outputs may not use. |
| Screen before reading | Injection, rumours and hype are removed before any agent reads text (`manipulation.py`) | Asking agents to ignore bad text | A scanner can miss things. Every removal is reported so a miss is visible. |
| Quarantine by passage | A poisoned paragraph is dropped, the rest of the document stays usable | Dropping the whole document | More code. A mostly-instruction document is still dropped whole. |
| Probability, calibrated | Platt scaling fitted walk-forward on the visible history only (`forecast.py`) | Raw scores, or a score fitted with future data | The honest result is modest: out-of-sample Brier 0.2582 against 0.25 for a coin flip, so no measurable skill; 0.2543 is the in-sample figure and is labelled as such. We report it as it is. |
| Slope floor of 0.2 | The Platt slope cannot go below 0.2 | A free fit, which would put every name at 50% when the score has no skill | A small cost in Brier, which the calibration table shows. |
| 20-day horizon | About four trading weeks | A shorter or longer window | Overlapping outcomes, so we sample every 10 sessions and scale the effective sample. |
| Portfolio caps | 8% per name, 25% per sector, 5% cash, 10% drawdown trigger, 10 names (`config.py`) | Sizing by conviction alone | The book is often mostly cash: 38.4% invested in the stub run. |
| Stated, not fitted | Correlation 0.35, expected excess return, and the drawdown estimate are stated constants | Estimating them from a 300-session window | Less precise, and labelled as heuristics. A short window cannot support a fitted matrix honestly. |
| Standard library only | No dependencies, no install step | A web framework, pandas, a model SDK | More hand-written code. Nothing to break on a judge's machine. |
| Free live data | Yahoo Finance chart endpoint for prices, Google News RSS for text, NSE corporate announcements for filings, cached on disk with URL and fetch time | Paid feeds, or scraping exchange sites | No social feed on live data. BSE blocks anonymous access, so filings are the NSE copy of a dual-listed disclosure. Said plainly in `run_meta.json`. |
| Deep filings | Every material announcement NSE holds for the 25 names over twelve months, 3,066 documents carrying the filing PDF's own text, admitted at up to 60 documents per company, newest first | Six announcements per company | A corpus the size of a professional desk, quoted from the filing itself. Costs an 8.0 MB bundle and a 9.9 s cold run; news and macro are admitted before filings so a deep filings window cannot drop every headline, and audit recitals and date tables are filtered out at the pull so a compliance paragraph is never quotable evidence. |
| Stub bundle for demos | `data/stub`, made with a fixed seed, with planted traps | Using live data only | The demo numbers describe the stub, not the real market, and are labelled that way. |
| Paper only | No broker, no orders | Any live trading | None, on purpose. |

## Things we know are not finished

- **Model prose is unchecked.** Only the quotes a model returns are verified; the sentences around them are not
  (`docs/CITATIONS.md`).
- **`max_passage_chars` does nothing yet.** `config.EVIDENCE["max_passage_chars"]` is read nowhere; `chunk_document` has
  its own default of 1400. The drawdown estimate also writes `20/252` directly rather than reading `horizon_days`.
- **No edge is claimed.** The calibrated score is slightly worse than a coin flip on the visible history.
- **Interpreter drift.** The Brier numbers move by 0.0007 between Python 3.10.12 and 3.12.3.
