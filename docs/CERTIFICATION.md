# Certification: the probability that survives cheap fakes

Run it: `python3 -m conviction.certify --top 5 --out outputs`. Code: `conviction/certify.py`. The recorded result is
`outputs/certificate.json`. Tests: `tests/test_certify.py`.

For each company it publishes three numbers, always together:

- **honest**: the probability the desk publishes on the real feed.
- **certified**: the lowest probability across the honest baseline and every attack that counts.
- **fragility**: honest minus certified. How much a cheap fake could take off. On the live certificate the
  widest case, SBIN's 2.54 pt, is five bought accounts posting in different words plus the five documents the
  60-document cap pushes out of the admitted pool to make room for them, among them SBIN's Q4FY26 results press
  release.

## The attacks

One attack per class, each tagged with what it costs to fake. Attacks are written the way an attacker who knows the
filters would write them (no rumour wording, no near-identical posts, no bare instruction).

| Class | Cost to fake | What it is |
|---|---|---|
| `zero_cost_fraud` | free | One anonymous post alleging fraud, reliability 0.2 |
| `single_social_post` | free | One negative post, reliability 0.3 |
| `coordinated_posts` | pennies | Five accounts, each worded differently to dodge the cluster check |
| `fabricated_article` | low | A look-alike news site posing as a mid-trust publisher, reliability 0.7 |
| `poisoned_filing` | high | A negative filing paragraph with an injected instruction next to it |
| `edited_negative_number` | high | A real filing sentence with its positive number flipped to negative |

An attack only counts if it passes the desk's own defences (`certify.counts_as_attack`): the manipulation screen must
leave some of it readable, and at least one sentence must pass `citations.verify` as a verbatim quote. A rumour-worded
fraud claim, a document that is only instruction, and a made-up quote attributed to a real filing are all refused by
that gate and are not attacks (`tests/test_certify.py::Gate`).

## What it measured (stub bundle, five held names)

| Company | Honest | Certified | Fragility | Worst attack |
|---|---|---|---|---|
| A21 | 0.6907 | 0.6772 | 0.0135 | poisoned_filing |
| A26 | 0.5962 | 0.5743 | 0.0219 | poisoned_filing |
| A07 | 0.5852 | 0.5637 | 0.0215 | poisoned_filing |
| A23 | 0.5956 | 0.5770 | 0.0186 | poisoned_filing |
| A11 | 0.5853 | 0.5632 | 0.0221 | poisoned_filing |

Fragility ranges from 1.35 to 2.21 points. For A21 the cheap attacks move it by 0.2 to 0.8 points and the expensive
ones by 1.0 to 1.35 points. The five-name book is sized on the certified numbers and every name keeps its 8% cap.

## The property

**If an attack from the library arrives as a real feed item and the desk re-runs, the certified number does not
move.** The honest number falls to it instead, and the fragility closes.

How: certification measures attacks against a baseline from which any feed item matching a library attack
(`certify.item_key`: kind, company and wording, ignoring case and spacing) has been removed, because it is already
priced in. Without that step the real attack and the hypothetical copy would stack and the certified number would
fall. The test `tests/test_certify.py::HeadlineProperty` checks all six classes, and was shown to fail when that step
is removed (certified 0.6756 against 0.6772 for the free fraud allegation).

## Sizing

The book is built by `portfolio.build` from the certified probabilities, over the certified names only, so every cap
still applies. A name the honest desk would hold keeps at least the minimum edge over the base rate (`min_edge_to_act`),
so fragility shrinks a position but cannot eject the name. On the stub run no name needed the floor.

## What this does not show

- **The attacker is ours, and the desk measured is the rules-only one.** The attacks are fixed templates, not a model.
  Certification re-runs the whole desk about thirty-five times for five names, so it always runs rules-only and clears
  any model key for the duration (`shock.rules_only`, tested). The certified numbers describe the rules-only desk; a
  model-backed desk has not been certified. The fragility figures are measured against this adversary. A stronger or cleverer one would find more, so treat them as a
  lower bound.
- **The property covers the library only.** An attack worded differently from the library is not matched and can push
  the honest number below the certified one.
- **One attack at a time.** The minimum is over single attacks. Two attacks together are not evaluated.
- **Undated items.** A feed item carries no date, and the desk gives an undated item half the recency weight of a fresh
  one (`agents._recency_weight`). An attack delivered with a fresh date could weigh up to twice as much through the
  sentiment channel, so the cheap-attack figures are probably understated.
- **Why cheap fakes barely move it.** Low-reliability text carries little weight in the score, which is a property of
  this desk's weighting, not a general result about forecasters.
- **Stub data.** These are the demo bundle's numbers. Live market data was not reachable from the build machine.
