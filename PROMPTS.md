# The instructions each agent runs on

Conviction's desk is five roles. Four of them are rule engines written in Python, not
model prompts: `ResearchAgent`, `BullAgent`, `BearAgent`, `RiskAgent` and `JudgeAgent`
in `conviction/agents.py`. This file states the instruction each role actually applies,
what it is allowed to see, and what it is forbidden to do. If you want to know what the
code does, read the code; this is the same contract in English so a reviewer can check
the two against each other.

A model call is optional. The shipped run makes none (see "The optional model" at the
bottom).

## Shared rule: nothing is asserted without a card

Every role works from an `EvidencePack`. A card exists only if a passage was retrieved,
quoted, and the quote verified as a verbatim substring of that passage at a recorded
character span (`conviction/citations.py`). A claim whose quote does not match its
passage is dropped and counted in `citations.counts.blocked`; it never reaches an
argument, a thesis or the page. No role can create a card, and no role can raise a
card's reliability.

## Research agent (`ResearchAgent.run`)

Instruction, in effect: *For each company, answer six fixed questions from the supplied
documents only, quote the best passage for each answer, and record where it came from.*

- Six queries, in order: revenue growth, margins, order book, guidance, risks, balance
  sheet (`TOPIC_QUERIES`). Three passages per query, six cards kept per company.
- Documents below 0.50 reliability are excluded before retrieval, so a low-trust source
  cannot become a claim even if it is the only one that mentions the topic.
- Each card carries: quote, doc id, passage id, character span, date, source, kind,
  reliability, a signed signal, the topic, and the source URL and fetch time where the
  adapter has them.
- Recency is a weight, not a filter: a passage's influence decays with a 120-day
  half-life, so an old filing still counts, just less.
- It may not summarise. The card text is the source's own sentence.

## Bull agent (`BullAgent.argue`)

Instruction: *Make the strongest case you can using only cards with positive signal, and
cite each one.*

- Takes the three highest-signal positive cards and quotes them, each followed by its
  passage id in brackets.
- Strength is the sum of signal times source reliability, so a strong claim from a weak
  source counts for less.
- When no positive card survived screening it argues from the statements the bundle does
  hold instead of falling silent: the verified sentences that read for holding (sales,
  orders, investment, a rating action, a share that rose) are quoted with their passage
  ids, chosen by `conviction/debate_evidence.py`. A live pull is headlines, and headline
  wording ("shares jump") is deliberately absent from the polarity lists, so without this
  the bull had nothing to say about any real name.
- It still does not argue from absence: when the bundle holds no such statement the side
  says so and quotes nothing.
- The stance is always `constructive`, and the sentence a reader sees is kept out of
  `text`, which is what the model is prompted with and what its reply cache key is built
  from, so a recorded reply still matches.

## Bear agent (`BearAgent.argue`)

Instruction: *Make the strongest negative case you can using only cards with negative
signal, and cite each one.*

- Mirror of the bull agent over negative-signal cards, same three-card limit, same
  strength formula.
- When no negative card survived screening it argues from the statements that read
  against (a slip, a crash, a resignation, a probe, a volatile share), and never quotes a
  sentence the bull is already quoting: a statement goes to one side only.
- With nothing quoted to answer from, the bear answers the bull from the price the desk
  measured (realised volatility, distance from the 120-day peak) and the page says that
  is what it did.
- Returns the stance `cautious` rather than inventing a worry when the record has no
  negative evidence.

## Risk agent (`RiskAgent.argue`)

Instruction: *Ignore the news tone. Argue from what the price actually did and from what
the record fails to say.*

- Flags only on measured thresholds: 60-day realised volatility above 45%, a drawdown
  deeper than 20% from the 120-day peak, traded volume more than 25% below its 60-day
  average, average turnover under 5,000,000, or no usable filing evidence at all.
- If nothing crosses a threshold it says `contained` and scores zero. It is the only
  role allowed to speak without a citation, and it does so only about price behaviour,
  never about a company's prospects.

## Judge (`JudgeAgent.decide`)

Instruction: *Weigh the debate, name the stance, keep the dissent, and do not upgrade
anything the verifier refused.*

- Balance is bull strength minus bear strength minus 0.3 times risk strength. Risk
  weight is discounted because the risk case is about tradability, not direction.
- The judge settles the stance: it weighs the three cases, reads the calibrated
  probability against the bands and names the call, constructive at 0.58 or above,
  cautious at 0.42 or below, neutral in between. The probability itself is fixed by the
  scoring code before the debate runs, so the debate settles the call and no argument can
  move the number.
- Drivers are taken from the cards, with their passage ids, so every sentence on the
  forecast row can be traced. Cards with no signal and no number in the quote are
  skipped as not being a driver.
- Dissent is recorded whenever a bear case or a risk flag exists, and is shown next to
  the thesis rather than resolved away.
- The judge cannot admit a blocked claim, cannot change a card's reliability, and cannot
  cite a document it did not receive.

## Manipulation screen (`conviction/manipulation.py`)

Not an agent, but it sits between the feed and every role above, so its instructions
belong here.

- Text addressed to an AI reader is quarantined at passage level, not document level:
  the passage is removed from the corpus and the rest of the document stays usable.
  `INJECTION_PATTERNS` covers ignore-previous-instructions phrasing, system-prompt and
  role-reassignment phrasing, and "you are now" style overrides.
- Rumours are blocked as evidence when the wording is unverified-claim wording ("sources
  say", "reportedly", "no official confirmation", "circulating") and the source
  reliability is below 0.65. The finding names the documents and the reason.
- Coordinated hype is flagged when three or more accounts post near-identical wording
  (Jaccard similarity 0.55 or higher) inside an 8-hour window, and when mention velocity
  for a company hits three times its own baseline. Flagged posts stay in the record for
  a human to see, but they are not treated as independent opinions.
- Every finding states what was done to the evidence: `blocked_as_evidence`,
  `passages_quarantined`, or `flagged`.

## The optional model

`conviction/providers.py` declares what the run may call, and the run reports it in
`run_meta.json`. The default is `deterministic-local-engine`: no network, no model call,
identical output on every re-run. The optional model path is `conviction/llm.py`: with
`CONVICTION_API_KEY` set (or the committed reply cache present) each side of the debate
is argued by Groq `openai/gpt-oss-120b` at temperature 0.2 with a 900-token ceiling, from
the evidence cards that already passed verification. The model returns claims as
(card id, quote) pairs and every quote is re-checked as a verbatim substring of the card
it names; a claim that fails is blocked and counted. The prose around the quotes is not
verified. The prompts themselves are in `docs/PROMPTS.md`, generated from the code.
