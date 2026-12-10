"""Monte Carlo VaR and CVaR on the book: deterministic, ordered, zero for a flat book."""
from __future__ import annotations

import random
import unittest
from datetime import date, timedelta
from types import SimpleNamespace

import offline  # noqa: F401 - clears any real key and fixes the working directory

from conviction.montecarlo import BLOCK_LENGTH, N_PATHS, SEED, monte_carlo


def _prices(closes):
    day = date(2026, 1, 1)
    return [SimpleNamespace(date=(day + timedelta(days=i)).isoformat(), close=c)
            for i, c in enumerate(closes)]


def _wiggle(n=60):
    rng, out, c = random.Random(7), [], 100.0
    for _ in range(n):
        c *= 1.0 + rng.gauss(0.0, 0.02)
        out.append(c)
    return out


HOLDINGS = [{"company": "A", "weight": 0.4}, {"company": "B", "weight": 0.3}]
PRICES = {"A": _prices(_wiggle()), "B": _prices([100 + i for i in range(60)])}
AS_OF = "2026-03-31"


class MonteCarlo(unittest.TestCase):
    def test_same_answer_twice_and_stated_parameters(self):
        one = monte_carlo(HOLDINGS, PRICES, AS_OF)
        self.assertEqual(one, monte_carlo(HOLDINGS, PRICES, AS_OF))
        self.assertEqual((one["seed"], one["paths"], one["block_length"]),
                         (SEED, N_PATHS, BLOCK_LENGTH))
        self.assertEqual((SEED, N_PATHS, BLOCK_LENGTH), (20260101, 10000, 5))
        self.assertEqual(one["history_returns"], 59)
        self.assertNotEqual(one, monte_carlo(HOLDINGS, PRICES, AS_OF, seed=1))

    def test_cvar_at_least_var_and_99_at_least_95(self):
        lv = monte_carlo(HOLDINGS, PRICES, AS_OF)["levels"]
        for level in lv.values():
            self.assertGreaterEqual(level["cvar"], level["var"])
            self.assertGreater(level["var"], 0)
        self.assertGreaterEqual(lv["99%"]["var"], lv["95%"]["var"])
        self.assertGreaterEqual(lv["99%"]["cvar"], lv["95%"]["cvar"])

    def test_zero_volatility_book_has_no_loss(self):
        flat = {"A": _prices([100.0] * 60)}
        lv = monte_carlo([{"company": "A", "weight": 0.5}], flat, AS_OF)["levels"]
        for level in lv.values():
            self.assertEqual(level, {"var": 0.0, "cvar": 0.0})

    def test_no_history_says_unavailable(self):
        self.assertFalse(monte_carlo(HOLDINGS, {"A": [], "B": []}, AS_OF)["available"])


if __name__ == "__main__":
    unittest.main()
