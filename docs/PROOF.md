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
| 127 tests | `python3 -m unittest discover -s tests 2>&1 \| tail -4` | `Ran 127 tests` then `OK` |
| 115 claims verified | `python3 -c "import json;print(json.load(open('outputs/citations.json'))['counts']['verified'])"` | `115` |
| 0 claims blocked | `python3 -c "import json;print(json.load(open('outputs/citations.json'))['counts']['blocked'])"` | `0` |
| Brier: coin flip, uncalibrated, calibrated | `python3 -c "import json;print(json.load(open('outputs/run_meta.json'))['calibration']['brier'])"` | `0.25`, `0.3293`, `0.2543` (the same on 3.10.12 and on 3.12.3; see the note below) |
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

The headline pair, 0.2543 calibrated and 0.3293 uncalibrated over 180 resolved calls, was computed on Python 3.10.12. The score shows no measurable skill beyond a coin flip on this history. A fresh run of this tree on Python 3.12.3 (checked 2026-12-09) printed the same pair, 0.2543 and 0.3293, so no interpreter gap shows on the current code. An earlier tree did show a 0.0007 gap between 3.10.12 and 3.12.3, and we never found its cause. The coin-flip Brier remains 0.25.
Check yours with `python3 --version`. Note that `run` overwrites `outputs/`; read the committed pair first with
`git show HEAD:outputs/run_meta.json`.

## What "verified" means

A claim is verified only if its quote is an exact piece of the cited passage, the passage is the one named, and any
number in the claim appears in both the quote and the passage. `tests/test_pipeline.py` has a test for each way of
failing: a made-up quote, a reworded quote, a number from the wrong passage, and an unknown passage.
