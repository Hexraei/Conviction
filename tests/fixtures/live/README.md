# Live fixtures

`tests/test_live.py` runs the live path with the network replaced, so these files are what
it reads instead of the two real endpoints.

| File | Where it comes from |
|---|---|
| `news_tcs.xml` | A real Google News RSS response, recorded on 10 December 2026 for the query `TCS NSE`, trimmed to its first eight items. Titles, publishers, links and dates are as the feed returned them. |
| `chart_RELIANCE.json`, `chart_TCS.json`, `chart_HDFCBANK.json`, `chart_ITC.json`, `chart_LT.json`, `chart_INDEX.json` | The Yahoo Finance chart response shape, filled with the committed stub bundle's own price series (the last 90 sessions of five companies and the index), one file per symbol. |

Why the chart files are built rather than recorded: the chart endpoint answers HTTP 429 to
the machine that runs the tests, so no response could be recorded there. These files
exercise the parser, the cache writer and the whole run, which is what the tests are for.
They are not market data, and nothing in the repository's claims about live runs is derived
from them: a figure about a live pull comes only from a pull that happened.

When a real chart recording is available, drop it in under the same file name. Nothing else
has to change, because the tests assert structure (rows present, a URL per request, a
verified claim) rather than any particular price.
