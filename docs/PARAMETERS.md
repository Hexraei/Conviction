# Every number that changes the desk's behaviour

Each entry gives the value, where it lives, and why it is that value. Nothing here is
tuned per company or per run; the same numbers apply to every name in every run, which is
what makes two runs comparable.

## Evidence intake (`conviction/config.py`, `EVIDENCE`)

| Value | Setting | Why |
| --- | --- | --- |
| 3 | `per_query` | Passages retrieved per topical question. Three is enough to find the sentence that answers it without padding the pack with near-duplicates. |
| 6 | `top_k` | Cards kept per company after scoring. Caps how much a single company can influence the judge. |
| 0.50 | `min_reliability` | Floor for a document to support a claim. A source below half reliability cannot become evidence even if it is the only one on the topic. |
| 120 days | `recency_half_life_days` | Age weight on a passage. A filing from two quarters back still counts, at half weight. |
| 1400 chars | `max_passage_chars` | Passage size. Long enough for a full sentence with its qualifiers, short enough that a quote is checkable by eye. |

## Budget (`conviction/config.py`, `BUDGET`)

| Value | Setting | Why |
| --- | --- | --- |
| 24 | `max_evidence_cards` | Ceiling on cards per company, enforced so a verbose document set cannot crowd out the rest of the book. |
| 60 | `max_docs_per_company` | Document cap per company, enforced where documents are admitted in `pipeline.run`: news and macro are admitted first, then filings in corpus order, and the rest are counted in `run_meta.json → budget.documents_dropped_over_cap`. |
| 60,000 | `max_llm_tokens` | Token ceiling for a run. The ledger is charged for the phrasing work the desk does and checked before each company in `pipeline.run`, so the run stops cleanly and says where it stopped. The demo run spends about 5,900 of it. |

## Forecast (`conviction/config.py`, `FORECAST`; `conviction/forecast.py`)

| Value | Setting | Why |
| --- | --- | --- |
| 20 trading days | `horizon_days` | About four weeks: long enough for a thesis to resolve, short enough that the outcome is still attributable to it. |
| 0.05 / 0.95 | `min_prob` / `max_prob` | Probability clamp. The desk never claims certainty it cannot have. |
| 0.03 | `min_edge_to_act` | Edge over the base rate before a name can be held. Below this the signal is inside the noise, so the book stays in cash. |
| 0.58 / 0.42 | stance thresholds (`JudgeAgent.decide`) | Constructive above 0.58, cautious below 0.42. The dead band stops the desk flipping stance on a rounding difference. |
| 0.3 | risk weight in the judge's balance | The risk case is about tradability, not direction, so it is discounted relative to bull and bear. |
| 0.9 / 0.7 / 0.8 / -0.6 / 0.3 / 0.2 / 0.6 | `FEATURE_WEIGHTS` for 20-day momentum, 60-day momentum, relative strength, volatility, drawdown, volume trend, sentiment | Cross-sectional weights, applied after each feature is standardised, so no feature wins by having a bigger unit. |
| 0.2 | Platt slope floor (`fit_platt`) | Without a floor, a score with no measurable skill collapses every name to 50% and the desk says nothing. The floor keeps calls differentiated and the calibration table shows what the floor costs. |
| 30 pairs | minimum for a fitted Platt scale | Below 30 resolved observations the fit is noise, so the default a=0.9, b=0.0 is used and `fitted` is reported as false. |
| a in 0.2..2.0 step 0.1, b in -1.5..1.5 step 0.25 | Platt grid | Coarse grid, stated so the fit can be reproduced exactly rather than depending on a solver. |
| 0.45 | macro tilt multiplier (`build_forecast`) | A market-wide tone moves every name's probability in the same direction; relative ranking is unchanged and the book de-risks. Half-weight keeps a macro read from dominating single-name evidence. |
| 90 days | sentiment half-life (`sentiment_by_company`) | Tone decays faster than a filing's factual content, so it gets a shorter half-life than the 120-day evidence weight. |
| step 10 sessions | walk-forward sampling (`calibration_report`) | Overlapping 20-day outcomes sampled every 10 sessions; the effective sample is scaled by step/horizon so the standard error is not overstated. |

### Calibration numbers and the interpreter

The stub panel's Brier figures, stored in `outputs/forecast.json` (0.2543 calibrated in sample,
0.3293 uncalibrated, 180 resolved calls), were computed on Python 3.10.12. The README's headline
figures are the live run's, in `outputs/live/forecast.json`. The same tree on Python
3.12.3 gives 0.2538 and 0.3298: a 0.0007 difference between interpreters, with the same conclusion,
since neither beats a coin flip by more than one standard error on this history. The number is
stated with the interpreter that produced it so it can be reproduced rather than argued about.

## Portfolio (`conviction/config.py`, `LIMITS`; `conviction/portfolio.py`)

| Value | Setting | Why |
| --- | --- | --- |
| 0.08 | `max_position` | Single-name cap. At 12 names, no single thesis can take the book down on its own. |
| 0.25 | `max_sector` | Sector cap, so a sector-wide shock cannot arrive through four names at once. |
| 0.05 | `min_cash` | Always some dry powder; a paper book with no cash cannot be rebalanced. |
| 0.10 | `max_drawdown` | De-risk trigger on estimated peak-to-trough. Crossing it scales every position by `risk_scale_on_breach`. |
| 0.60 | `risk_scale_on_breach` | How much of the book survives a drawdown breach. |
| 10 | `max_names` | Position count cap, so the book stays explainable line by line. |
| 0.85 | `gross_target` | Invested fraction before caps bite. |
| 0.20 | `EXIT_DRAWDOWN` | A held name this far below its own high over the visible window leaves the book at the next rebalance, and the book is rebuilt from the names that are left. Applied, with a floor: `exits.INVESTED_FLOOR` 0.50 stops the rule from leaving the book less than half invested, and an exit it blocks is reported as blocked rather than dropped. Reported in `portfolio.json` -> `exit_rule`, measured on the same history in `drawdown_rule_test`. On the committed bundle the rule cuts the whole-window drawdown from 9.20% to 8.45%, at 54.1% invested at the end against 58.9%, and leaves the worst single step where it was, 7.43% to 7.39%. One exit goes through and 26 are blocked by the 0.50 floor, which makes the rule closer to holding the book than to a risk control on this history. |
| 3.0 | `DRAWDOWN_MULTIPLE` | Estimated worst dip over the horizon = horizon volatility times this. Set from the dips the desk's own books took: on the committed live data the worst 20-session dip was 2.91 times horizon volatility, 7.73% against 2.66%, so 3.0 covers it. A floor from 13 overlapping windows of one history, not a forecast. |
| 20 sessions | `drawdown_backtest` step | The book's realised dip, walked over the visible history in steps of the forecast horizon, so the stated estimate (horizon vol x 3.0) can be read against what actually happened. The like-for-like figure is the deepest dip inside one step; the whole-window figure is reported beside it and is the larger question. On the committed bundle the whole window is 9.11% and the worst step 7.73%, with 0 of 13 steps deeper than the estimate. The weights are today's applied backwards: this measures the sizing, not a strategy's record. |
| 10,000 | `montecarlo.N_PATHS` | Resampled 20-session paths for the book's VaR and CVaR (`portfolio.json` -> `monte_carlo`). Enough that the 99% tail rests on 100 paths and the figures do not move in the fourth decimal with the seed. |
| 5 sessions | `montecarlo.BLOCK_LENGTH` | Block length of the bootstrap of daily book returns: a week of consecutive sessions stays together, so volatility clustering survives the resample that single-day draws would break up. |
| 20260101 | `montecarlo.SEED` | Fixed seed, so the same committed history gives the same VaR and CVaR on every run. A resample of one history, not a forecast: it cannot show a loss the history did not contain. |
| 0.10 wide, 20 calls | `band.BUCKET_WIDTH`, `band.MIN_CALLS` | Calibration band on each forecast (`forecast.json` -> `band`): the out-of-sample walk-forward calls, ten equal-width probability buckets, observed hit rate with a Wilson 90% interval. A bucket with fewer than 20 calls says so instead of giving a number. |
| 0.35 | `CORRELATION` | Stated pairwise correlation assumption for a single-market book. Deliberately conservative: it makes the estimated worst dip larger than an independence assumption would. |
| 0.30 / vol | risk-parity sizing | Position size scales with edge and inversely with realised volatility, so a volatile name gets a smaller position for the same conviction. |
| 0.005 | minimum weight | Positions below half a percent are dropped as noise rather than shown as holdings. |
| 0.20, capped at 0.08 | expected excess per position | Deliberately conservative conversion from probability edge to expected return. |

## Stress tests (`conviction/portfolio.py`, `stress`)

Five scenarios, each a named shock applied to the current book: policy rate +100bps,
largest sector -15%, momentum reversal, liquidity gap (flat 5% exit cost on the whole
book), and a fraud headline on the largest holding (-25% there, -2% elsewhere). Each
reports its impact as a fraction of the book. The point is a number the reader can argue
with, not a reassurance.

## How a claim's direction is decided (`conviction/manipulation.py`, `conviction/agents.py`)

A claim is bullish or bearish because of a fixed word list, not because a model read it.
`POSITIVE_WORDS` and `NEGATIVE_WORDS` are plain Python sets; `_polarity` counts the words
from each that appear in the sentence and returns `(positive - negative) / (positive +
negative)`. Three consequences worth knowing:

- The lists hold words that carry a direction on their own (grew, expanded, improved;
  contracted, pressured, fell, impairment). Topic nouns such as `margin`, `order`,
  `demand` and `guidance` are deliberately absent: "margin contracted" and "margin
  expanded" share every topic word and mean opposite things.
- A negative percentage decides the direction by itself. "Revenue grew -0.8% year on
  year" returns -1.0, because a falling number is the news and the verb around it is
  grammar.
- The rule is deterministic and auditable: the same sentence always scores the same, and
  a reader can check a verdict against two lists of about twenty words. That is the whole
  mechanism; there is no model in this step.

## Manipulation (`conviction/config.py`, `MANIPULATION`)

| Value | Setting | Why |
| --- | --- | --- |
| 0.55 | `similarity_threshold` | Jaccard similarity for near-identical wording. High enough that two people writing about the same filing in their own words do not trip it. |
| 8 hours | `coordination_window_hours` | Window in which near-duplicate posts count as one push. |
| 3 accounts | `coordination_min_accounts` | Two accounts agreeing is a conversation; three or more in a window is a pattern. |
| 3.0 | `hype_velocity_multiple` | Mentions must hit three times the company's own baseline, not an absolute number, so a quiet name and a busy name are judged the same way. |
| 0.35 | `unverified_reliability` | Reliability ceiling for unverified social chatter. Combined with rumour wording it blocks a claim as evidence, and a claim carried only by unnamed sources ("people familiar", "traders said", "asked not to be named") is blocked whatever the score, because a score says how careful an outlet usually is, not who told it this. |

## Risk agent thresholds (`conviction/agents.py`, `RiskAgent.argue`)

Realised 60-day volatility above 45%, drawdown beyond -20% from the 120-day peak, volume
more than 25% below its 60-day average, average turnover below 5,000,000, or no usable
filing evidence. Each is a tradability flag, not a view on the business.
