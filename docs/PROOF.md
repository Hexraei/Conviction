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
| 140 tests | `python3 -m unittest discover -s tests 2>&1 \| tail -4` | `Ran 140 tests` then `OK` |
| 115 claims verified | `python3 -c "import json;print(json.load(open('outputs/citations.json'))['counts']['verified'])"` | `115` |
| 0 claims blocked | `python3 -c "import json;print(json.load(open('outputs/citations.json'))['counts']['blocked'])"` | `0` |
| Brier: coin flip, uncalibrated, calibrated | `python3 -c "import json;b=json.load(open('outputs/run_meta.json'))['calibration']['brier'];print(b['coin_flip_0_5'],b['uncalibrated'],b['calibrated'])"` | `0.25`, `0.3318`, about `0.2485` on the stub desk |
| Brier holdout: legacy features, new features | `python3 -c "import json;h=json.load(open('outputs/run_meta.json'))['calibration']['brier_holdout'];print(h['before_legacy_features'],h['after_new_features'])"` | about `0.2516`, about `0.2505` |
| 8% name cap | `python3 -c "from conviction.config import LIMITS;print(LIMITS['max_position'])"` | `0.08` |
| 25% sector cap | `python3 -c "from conviction.config import LIMITS;print(LIMITS['max_sector'])"` | `0.25` |
| 5% cash floor | `python3 -c "from conviction.config import LIMITS;print(LIMITS['min_cash'])"` | `0.05` |
| 10% drawdown trigger | `python3 -c "from conviction.config import LIMITS;print(LIMITS['max_drawdown'])"` | `0.1` |
| Limits actually held in the run | `python3 -c "import json;print(json.load(open('outputs/portfolio.json'))['limit_checks'])"` | every value `True` |
| Run time | `time python3 -m conviction run --dataset data/stub --out outputs` | about 0.3 s (tests: longer on full suite) |
| Python version | `python3 --version` | 3.10 or newer |

The four limit numbers live in one place, `conviction/config.py`, in the `LIMITS` block. The portfolio code reads them
from there, so the README and the code cannot drift apart.

## Note on the Brier score

These come from `calibration_report` inside `conviction run`: a 250-day walk-forward on `data/stub`, Platt fit and blend
weight on the earliest 70% of pairs, and holdout Brier on the last 30% without retuning on that slice. A fresh run should
read calibrated Brier below the 0.25 coin flip on the stub desk (walk-forward pair count is in
`outputs/run_meta.json` under `calibration.observations`).

`run` overwrites `outputs/`. To reproduce the table, run the commands at the top of this file on your machine.

## What "verified" means

A claim is verified only if its quote is an exact piece of the cited passage, the passage is the one named, and any
number in the claim appears in both the quote and the passage. `tests/test_pipeline.py` has a test for each way of
failing: a made-up quote, a reworded quote, a number from the wrong passage, and an unknown passage.