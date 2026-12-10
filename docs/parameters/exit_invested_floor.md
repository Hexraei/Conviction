# exit_invested_floor

- **Setting:** `exits.INVESTED_FLOOR` in `conviction/exits.py`
- **Value:** `0.50`
- **Where it acts:** `conviction/exits.py`, `decide`
- **Pinned by:** `tests/test_docs.py` (fails if this file and the code disagree)
- **Behaviour test:** `tests/test_drawdown.py` walks a book twice and asserts the floor blocks an exit rather than letting it empty the book

## What it does

The exit rule may not leave the book less than half invested. Names that breach `EXIT_DRAWDOWN` are taken out in book order, best ranked first, until the next one would put the book under this line; that name and every one after it stay, and each blocked exit is reported with its weight and its fall.

## Why this value

A rule that empties the book always improves its own drawdown number. Without a floor the rule took the book from 63.2% invested to 20.2% on the visible history and the smaller drawdown was mostly the smaller book, which measures cash rather than safety. Half the book keeps the comparison honest: on the same history the rule with the floor cuts the realised drawdown from 10.82% to 9.12% and the worst 20-session dip from 8.36% to 7.83% while still ending 54.7% invested against 63.2%, so the improvement survives at comparable exposure.
