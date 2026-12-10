# Citations: how a claim is allowed through

The rule: **a claim reaches the output only if its quote is an exact piece of the passage it cites.** Everything else
is refused, kept with its reason in `outputs/citations.json` (`blocked`), and counted. The committed demo run has 115
verified claims and 0 blocked.

## Where it is enforced

| Step | Code |
|---|---|
| The research agent turns each sentence it picks into an evidence card with a document id, passage id, character span and quote. | `conviction/agents.py`, `ResearchAgent.run` |
| Every card becomes a `Claim` and is re-checked against the corpus. | `conviction/pipeline.py`, `run` calls `verify_all` |
| The check itself. | `conviction/citations.py`, `verify` (one claim) and `verify_all` (a batch) |
| A card whose claim failed is deleted from the evidence pack **before** any agent argues or any probability is computed. | `conviction/pipeline.py`, `run` (the loop that filters `pack.cards`) |

So a refused claim cannot reach a bull, bear or risk argument, the judge, the forecast, or the page.

## The three refusals that matter

These are the three a reviewer is most likely to test. Each has its own reason text, because "sloppy" and "made up"
are different problems.

| # | Refused when | Reason recorded | Enforced by | Test that proves it |
|---|---|---|---|---|
| 1 | The quote is not a word-for-word substring of the cited passage and is not close to any sentence in it. | `quote is not a verbatim substring of the passage` | `citations.verify`, the substring check | `tests/test_pipeline.py::CitationDiscipline.test_fabricated_quote_is_blocked` |
| 2 | The quote is a reworded version of a real sentence: at least 60% of its content words match a sentence in the passage, but it is not verbatim. | `paraphrase: the closest sentence in the cited passage shares N% of its wording, but the quote is not verbatim, so it cannot be checked` | `citations.verify`, using `best_overlap` (Jaccard overlap of content words, threshold 0.6) | `CitationDiscipline.test_paraphrase_is_refused_with_a_specific_reason` |
| 3 | A number in the claim exists elsewhere in the data but not in the cited passage. | `numbers [...] do not appear anywhere in the cited passage ...; a number that exists elsewhere in the dataset cannot borrow this passage's authority` | `citations.verify`, the number check against `passage.text` | `CitationDiscipline.test_right_number_wrong_passage_is_refused` |

## The other refusals

| Refused when | Reason recorded | Test |
|---|---|---|
| A number in the claim is not inside the quote itself. | `numbers [...] are not in the cited quote` | `CitationDiscipline.test_number_must_appear_in_the_quote` |
| The passage id does not exist. | `passage_id not in corpus` | `CitationDiscipline.test_unknown_passage_is_blocked` |
| The passage belongs to a different document than the claim says. | `doc_id does not match passage` | none |
| The passage was quarantined by the manipulation screen. | `passage status is quarantined` | none directly. `tests/test_pipeline.py::InjectionDepth.test_poisoned_passage_is_excluded_and_clean_ones_survive` shows such a passage is never retrievable, so it never becomes a card. |

A claim that passes gets its exact character span in the source, and its source link and fetch time when the passage
has them (`conviction/citations.py`, end of `verify`). `CitationDiscipline.test_real_quote_verifies_with_offsets`
covers the span.

The span is in the shipped document's own coordinates. The manipulation screen removes zero-width, bidi and soft-hyphen
characters before any agent reads a document, so a span measured on the cleaned text lands a few characters off the quote
in the file a reader opens: on the committed live pull that happened to 8 claims in two JSWSTEEL filings. `span_in_source`
(`conviction/corpus.py`) adds back the characters removed inside the span, so slicing the shipped text and removing those
characters again gives the quote exactly. `CitationDiscipline.test_a_span_names_the_shipped_text_after_the_screen_cleaned_it`
pins it.

## End-to-end checks

- `tests/test_pipeline.py::EndToEnd.test_every_published_claim_is_verified`: every claim in the output has a quote and
  a passage id.
- `EndToEnd.test_every_forecast_driver_has_a_verified_citation`: every driver shown under a forecast points at a
  verified passage.

## What this does not cover, stated plainly

- **In the shipped run the number checks cannot fire.** `pipeline.run` builds each claim with `text` equal to the
  card's `quote`, so any number in the claim is in the quote and the quote is already a substring of the passage. The
  number refusals (#3 and the quote check above) protect a claim whose text differs from its quote. They are tested on
  hand-built claims, and nothing in the current pipeline produces such a claim.
- **`citations.unsourced` is not called anywhere.** It would turn a claim with no citation into a refusal. Today the
  protection is structural instead: an agent cannot create a claim at all, only a card with a passage id.
- **The model path has its own gate, and it covers quotes only.** With a key set, `conviction/llm.py` has a model
  choose the sentences and write the prose around them. `llm.verify_model_claims` accepts a claim only if its card is in
  the evidence pack and its quote is a verbatim substring of that card's quote, and blocks and counts the rest
  (`tests/test_agentic.py::test_a_quote_that_is_not_verbatim_is_blocked`). This is a second check, separate from
  `citations.verify`, and the cards it checks against were already verified. The prose the model writes around its
  quotes is not checked. With no key the desk joins card quotes itself (`BullAgent.argue` and the others), so every
  word is a quote.
- **Verbatim does not mean true.** The check proves the desk quoted its source accurately, not that the source is
  right. Source reliability and the manipulation screen are what guard against a wrong source.
