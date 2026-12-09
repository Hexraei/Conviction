# Proof: every number, and how to check it

Run these from the repository root, with Python 3.10 or newer. Nothing needs installing. All numbers are for the demo
bundle `data/stub`, not the real market.

Start with one run, then read the numbers out of what it wrote:

```bash
python3 -m unittest discover -s tests
python3 -m conviction run --dataset data/stub --out outputs
```

| Number | How to get it | Expected |
|---|---|---|
| 37 tests | `python3 -m unittest discover -s tests 2>&1 \| tail -4` | `Ran 37 tests` then `OK` |
| 115 claims verified | `python3 -c "import json;print(json.load(open('outputs/citations.json'))['counts']['verified'])"` | `115` |
| 0 claims blocked | `python3 -c "import json;print(json.load(open('outputs/citations.json'))['counts']['blocked'])"` | `0` |
| Brier: coin flip, uncalibrated, calibrated | `python3 -c "import json;print(json.load(open('outputs/run_meta.json'))['calibration']['brier'])"` | `0.25`, `0.3347`, `0.2545` in the committed file; after your own run you will likely see `0.3298`, `0.2538` (see the note below) |
| 8% name cap | `python3 -c "from conviction.config import LIMITS;print(LIMITS['max_position'])"` | `0.08` |
| 25% sector cap | `python3 -c "from conviction.config import LIMITS;print(LIMITS['max_sector'])"` | `0.25` |
| 5% cash floor | `python3 -c "from conviction.config import LIMITS;print(LIMITS['min_cash'])"` | `0.05` |
| 10% drawdown trigger | `python3 -c "from conviction.config import LIMITS;print(LIMITS['max_drawdown'])"` | `0.1` |
| Limits actually held in the run | `python3 -c "import json;print(json.load(open('outputs/portfolio.json'))['limit_checks'])"` | every value `True` |
| Run time | `time python3 -m conviction run --dataset data/stub --out outputs` | about 0.3 s (tests: about 2 s) |
| Python version | `python3 --version` | 3.10 or newer; we ran 3.12.3 |

The four limit numbers live in one place, `conviction/config.py`, in the `LIMITS` block. The portfolio code reads them
from there, so the README and the code cannot drift apart.

## Note on the Brier score

The `outputs/run_meta.json` we committed holds 0.3347 and 0.2545. When we reran the same stub on a second machine, the
run wrote 0.3298 and 0.2538 (the run overwrites `outputs/`, so read the committed numbers with `git show HEAD:outputs/run_meta.json`
before you run). The coin-flip value (0.25) and every other number in this file matched. The gap is small, and the
calibrated score is above 0.25 either way. We have not found the cause yet. If you see the second pair, that is this
known gap, not a broken install.

## What "verified" means

A claim is verified only if its quote is an exact piece of the cited passage, the passage is the one named, and any
number in the claim appears in both the quote and the passage. `tests/test_pipeline.py` has a test for each way of
failing: a made-up quote, a reworded quote, a number from the wrong passage, and an unknown passage.
