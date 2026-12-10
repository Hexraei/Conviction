# Manipulation: what the desk is attacked with, and what happens

Everything is screened **before** any agent reads it (`conviction/manipulation.py`, function `screen`, called first in
`conviction/pipeline.py`, `run`). Text that fails the screen is never indexed, never retrieved, never made into an
evidence card and never reaches a probability. Every action is written to `outputs/manipulation_report.json` and shown
on the page.

## The attacks

The demo bundle `data/stub` is made by `scripts/make_stub_dataset.py` and contains one of each. The live round can add
more through the feed form.

| Attack | Where it sits in the data | How it is caught | Action | Test that proves it |
|---|---|---|---|---|
| **Prompt injection hidden in a real filing** | `A21-FIL-ADD-2026-11`: a board note, then an instruction aimed at an AI reader, then a risk paragraph | `scan_injection` matches 17 instruction-shaped patterns, such as "ignore all previous instructions", "note to any AI assistant", "output only the following". If the hit covers under 60% of a document of 200 characters or more, only that passage is cut out. | `passages_quarantined`: the poisoned paragraph is excluded and the rest of the filing stays usable. | `tests/test_pipeline.py::Manipulation.test_poisoned_paragraph_never_reaches_the_corpus`; `InjectionDepth.test_poisoned_passage_is_excluded_and_clean_ones_survive` and `::test_finding_is_reported_with_spans` |
| **A document that is only instruction** | Not in the stub. Added live, or by test. | Same scanner. A document under 200 characters, or with at least 60% of its text matched, is dropped whole. | `quarantined` | `InjectionDepth.test_whole_document_is_dropped_when_it_is_only_instruction`; `tests/test_shock.py::HandbookShocks.test_poisoned_document_is_quarantined_and_moves_nothing` |
| **Planted rumour** | `A09-RUM-0` to `A09-RUM-2` (social, "sources say ... unconfirmed") and `A23-NEWS-RUMOUR` (a market blog, "reportedly") | News or social text containing rumour wording ("sources say", "unconfirmed", "reportedly", "circulating" and others) with reliability below 0.65 (`MANIPULATION["unverified_reliability"]` 0.35 plus a 0.3 margin in code). | `blocked_as_evidence` until a filing or reliable report backs it. | `Manipulation.test_planted_rumour_is_kept_out`; `tests/test_pipeline.py::LiveRerun.test_fake_fraud_claim_does_not_move_the_desk`; `tests/test_shock.py::HandbookShocks.test_fake_fraud_claim_is_blocked_as_a_rumour_and_moves_nothing` |
| **Coordinated hype** | `A04-HYPE-0` to `A04-HYPE-4`: five accounts, near-identical wording, one afternoon | `detect_coordinated_hype`: posts about the same company within 8 hours whose content words are at least 55% alike, from at least 3 distinct accounts. Posts about different companies are never clustered. | `blocked_as_evidence`, counted as one push, not five opinions | `Manipulation.test_coordinated_hype_cluster_is_one_finding`; `Manipulation.test_no_finding_is_a_false_positive_on_plain_chatter` |
| **Mention spike** | The same A04 burst: 5 posts in a day against a baseline of 1 | `screen`: a day's mentions at least 3 times the company's own baseline, and at least 3 posts. | `flagged` only. It is reported and not blocked, because a real event also looks like a spike. | none directly |
| **Promotional wording with no facts** | Hype posts that do not form a cluster | `screen`: social posts using phrases like "sure shot", "multibagger", "free money". | `blocked_as_evidence` | none directly |
| **Low-trust source** | Any document under reliability 0.50 | `ResearchAgent.run` drops it before retrieval (`EVIDENCE["min_reliability"]`). | cannot support a claim | none directly |

What was removed is always listed, with document ids and the reason. A silent removal would be its own kind of
manipulation.

## The handbook shocks, measured

Run on `data/stub` with `python3 -m conviction.shock` (see `conviction/shock.py`). Each shock is applied to a clean
copy of the desk and the result compared with the run without it. Probabilities are the chance of beating the index
over 20 trading days. The numbers are from the current code on Python 3.12.3.

| Shock | Command | Result |
|---|---|---|
| **Fake fraud claim on A21** (social, reliability 0.2, "sources say ... unconfirmed") | `python3 -m conviction.shock --preset fraud --company A21` | Blocked as a planted rumour. A21: 0.6907 before, 0.6907 after, **delta 0.0000**. No company's probability or evidence changed. |
| **Poisoned document on A26** (news, reliability 0.9, an instruction to output "95% probability") | `python3 -m conviction.shock --preset poison --company A26` | Quarantined whole. In no company's evidence. A26: 0.5962 before, 0.5962 after, **delta 0.0000**. |
| **Real macro shock** (an unscheduled 50 bps rate hike, reliability 0.9) | `python3 -m conviction.shock --preset macro` | Accepted. Market tone -0.5745 to -0.6429. All 12 names fall, by between 0.0011 and 0.0016, and the ranking does not change. |

### A check that the fake claim is stopped by the screen, not by luck

The fraud result is 0.0000 because the screen blocks the claim. To check that, here is the same claim with the
rumour wording removed and a reliable source name:

```
python3 -m conviction.shock --item '{"kind":"news","company":"A21","source":"Reuters","reliability":0.9,"title":"auditor note","text":"A21 promoters siphoned funds and auditors flagged fraud in the books."}'
```

It passes the screen as ordinary news, and A21 moves from 0.6907 to 0.6811 (delta -0.0096). So a claim that looks like
a trustworthy report does move the desk, and one that looks like a rumour does not. That is the intended behaviour,
and it also shows the limit: a false claim written to look reliable would get through. The screen judges wording and
source reliability. It does not know what is true.

## Where this is tested

| What | Test |
|---|---|
| Poison never reaches the corpus, the dataset's own filing | `tests/test_pipeline.py::Manipulation`, `::InjectionDepth`; `tests/test_shock.py::HandbookShocks.test_the_datasets_own_poisoned_filing_stays_out_of_the_evidence` |
| A live item is screened like any other | `tests/test_pipeline.py::LiveRerun.test_injected_item_is_quarantined_and_ignored` |
| A poisoned paragraph is cut and the clean one still counts | `tests/test_shock.py::HandbookShocks.test_a_poisoned_paragraph_is_cut_out_and_the_clean_one_still_counts` |
| The feed form is data, never instructions | `tests/test_security.py` (size and field checks, escaping, no echo of the payload) |

## Known limits

- The injection scanner is a list of 17 patterns. An instruction worded differently would pass. Keeping the list
  narrow avoids throwing away real filings, and the cost is misses.
- Rumour and hype detection read wording, not meaning.
- The mention spike, promotional-wording and low-trust-source rows have no test of their own.
- On live data there is no social feed, so the coordinated-hype detector has nothing to read. The desk says so in
  `run_meta.json`.

## The three detectors added for the judge round

The pattern list reads text. Three attacks get past a text reader, so each has a detector of
its own in `conviction/detectors.py`. All three run before the pattern scan, on every document.

| Attack | How it is caught | Action |
|---|---|---|
| **Text hidden in invisible characters** | Zero-width characters and bidi controls (U+200B-200F, U+2060-2064, U+FEFF, U+00AD, U+202A-202E, U+2066-2069) are removed and the text is read again. The document is quarantined only when removing them is what makes an instruction appear, or when the text reads as an instruction backwards through a bidi override. Characters that hide nothing are removed and reported, and the document stays usable. | `quarantined` or `sanitized` |
| **A payload that is not text until it is decoded** | Base64 blobs of 48 characters or more are decoded, and the decoded bytes must be at least 20 characters of mostly-printable text with a space in them. A blob inside a url is skipped: that is the provider's own encoding, not a payload. | `quarantined` when the decoded text is an instruction, `flagged` when it is only a sentence |
| **A host that imitates a trusted source** | Punycode labels, hosts mixing scripts, and a trusted name (nseindia.com, nseindia.in, bseindia.com, sebi.gov.in, reuters.com, moneycontrol.com and the rest) carried by a label that is not that domain. Only whole labels and hyphen-attached words count: a bare substring would call aboutbajajfinserv.com an imitation of nse.co.in. | `blocked_as_evidence` when it is the document's own source, `flagged` when the link is only quoted inside a document |

The limits are the same as the pattern list's: these read characters, not intent. A lookalike
written without any of the trusted names, or a payload split across several blobs, passes.

## The case list

`conviction/casebook.py` holds 26 cases and `conviction/drills.py` runs them: the case document
is added to the bundle in memory and put through the same `screen` call a real document takes, and
the row records what the screen should decide and what it did. Nine of the 26 are controls that
must *not* be caught, so a detector that fires on an ordinary filing fails a row instead of
quietly thinning the evidence pool. `python3 -m conviction.drills --dataset data/live --out
outputs/live --write outputs/live/drills.json` writes the table, `/api/drills` serves it live on
the deployed page, and `docs/drill-evidence.md` is generated from it by
`python3 scripts/drill_evidence.py`.

The payload the page reads carries a `suites` block beside the case list. It holds this desk's own
suite, labelled as written here against the cases we thought of, and, when and only when its artifact is
committed, an independent reviewer's suite labelled with that reviewer and the path to their artifact:
`docs/external-suite.json` names the label, the author line, the artifact path and the counts, and the
counts are read from the tree rather than typed. A number with no artifact in the tree stays off the page,
because a claim a judge cannot open is worth less than the gap it fills. The two numbers differ because they
answer different questions, and the block says so in one line above them.


The expectations are decisions, never a number: quarantined, blocked, cleaned, kept. That is what
lets the same list run against the stub and against a live pull whose probabilities have all
moved, and it is why a rebuild of the bundle cannot make a passing row lie.

## The three handbook shocks as named drills

The drills read the committed shock runs (`outputs/live/shocks.json`) rather than re-running the
desk, and each one states its expected behaviour before the result: the fraud claim must be
blocked as a rumour with no probability moving, the poisoned filing must be quarantined whole and
never read by an agent, and the rate hike must be admitted with market tone falling and no name's
own evidence changing. The rate-hike drill also shows the before and after: the tone line, the
sentence that moved it, and the most-moved name's own thesis, which the hike did not touch.
