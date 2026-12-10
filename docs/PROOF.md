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
| 285 tests | `python3 -m unittest discover -s tests 2>&1 \| tail -4` | `Ran 285 tests` then `OK` |
| 300 tests | `python3 -m unittest discover -s tests 2>&1 \| tail -4` | `Ran 300 tests` then `OK` |
| 307 tests | `python3 -m unittest discover -s tests 2>&1 \| tail -4` | `Ran 307 tests` then `OK` |
| 115 claims verified | `python3 -c "import json;print(json.load(open('outputs/citations.json'))['counts']['verified'])"` | `115` |
| 0 claims blocked | `python3 -c "import json;print(json.load(open('outputs/citations.json'))['counts']['blocked'])"` | `0` |
| Brier: coin flip, uncalibrated, calibrated | `python3 -c "import json;print(json.load(open('outputs/run_meta.json'))['calibration']['brier'])"` | `0.25`, `0.3293`, `0.2582` calibrated out of sample on 132 calls (`calibrated_in_sample` is 0.2543 on all 180; see the note below) |
| 8% name cap | `python3 -c "from conviction.config import LIMITS;print(LIMITS['max_position'])"` | `0.08` |
| 25% sector cap | `python3 -c "from conviction.config import LIMITS;print(LIMITS['max_sector'])"` | `0.25` |
| 5% cash floor | `python3 -c "from conviction.config import LIMITS;print(LIMITS['min_cash'])"` | `0.05` |
| 10% drawdown trigger | `python3 -c "from conviction.config import LIMITS;print(LIMITS['max_drawdown'])"` | `0.1` |
| Limits actually held in the run | `python3 -c "import json;print(json.load(open('outputs/portfolio.json'))['limit_checks'])"` | every value `True` |
| Run time | `time python3 -m conviction run --dataset data/stub --out outputs` | about 0.3 s (tests: about 2 s) |
| Python version | `python3 --version` | 3.10 or newer; headline numbers from 3.10.12 |

The four limit numbers live in one place, `conviction/config.py`, in the `LIMITS` block. The portfolio code reads them
from there, so the README and the code cannot drift apart.

## Note on the Brier score

The headline is the out-of-sample Brier: 0.2582 calibrated against 0.25 for a coin flip, on the 132 calls whose curve was fitted only on earlier dates whose outcomes had resolved (an embargo of two date blocks). Skill is -0.0082 with a standard error of 0.0186: no measurable skill. The in-sample 0.2543 over all 180 calls is printed beside it as `calibrated_in_sample` and is not a skill claim. Uncalibrated is 0.3293. Measured on Python 3.12.3 on 2026-12-09; the earlier 3.10.12 comparison belonged to the in-sample figure and has not been repeated. A harsher fit (free slope, shrinkage toward the base rate) scores 0.2548 out of sample but leaves every probability near 52% and the book empty; it is not shipped.
Check yours with `python3 --version`. Note that `run` overwrites `outputs/`; read the committed pair first with
`git show HEAD:outputs/run_meta.json`.

## What "verified" means

A claim is verified only if its quote is an exact piece of the cited passage, the passage is the one named, and any
number in the claim appears in both the quote and the passage. `tests/test_pipeline.py` has a test for each way of
failing: a made-up quote, a reworded quote, a number from the wrong passage, and an unknown passage.
