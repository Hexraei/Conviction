"""The drawdown backtest and the exit rule: measured, reported, and not yet resizing.

The page states an estimated max drawdown (horizon volatility times 1.6, a heuristic). The
backtest walks the committed weights over the visible history so the realised figure can be
read next to the estimate. The exit rule names a held stock that has fallen below its own
high. Neither changes a weight: the book's numbers are quoted on the page, in the README and
in the video, so a rule that moves them has to be decided, not shipped inside a report.
"""

from __future__ import annotations

import unittest

import offline  # noqa: F401 - clears any real key before anything else

from conviction.adapter import PriceRow
from conviction.portfolio import EXIT_DRAWDOWN, drawdown_backtest, exit_rule

HOLDING = {"company": "AAA", "weight": 0.10}


def _prices(closes: list[float], start: int = 1) -> list[PriceRow]:
    rows = []
    for i, close in enumerate(closes):
        day = start + i
        rows.append(
            PriceRow(
                date=f"2026-{1 + day // 28:02d}-{1 + day % 28:02d}",
                open=close,
                high=close,
                low=close,
                close=close,
                volume=1000.0,
            )
        )
    return rows


class ExitRule(unittest.TestCase):
    def test_a_name_far_below_its_own_high_leaves(self):
        prices = {"AAA": _prices([100.0, 120.0, 120.0 * (1 - EXIT_DRAWDOWN - 0.05)])}
        report = exit_rule([HOLDING], prices, as_of="2099-01-01")
        self.assertEqual([e["company"] for e in report["exits"]], ["AAA"])
        self.assertGreaterEqual(report["exits"][0]["drawdown_from_peak"], EXIT_DRAWDOWN)

    def test_a_name_near_its_high_stays(self):
        prices = {"AAA": _prices([100.0, 120.0, 118.0])}
        self.assertEqual(exit_rule([HOLDING], prices, as_of="2099-01-01")["exits"], [])

    def test_the_threshold_is_stated_in_the_report(self):
        report = exit_rule([HOLDING], {"AAA": _prices([100.0, 101.0])}, as_of="2099-01-01")
        self.assertEqual(report["threshold"], EXIT_DRAWDOWN)
        self.assertEqual(report["checked"], 1)


class DrawdownBacktest(unittest.TestCase):
    def test_a_falling_book_shows_a_realised_drawdown(self):
        prices = {"AAA": _prices([100.0 - i for i in range(60)])}
        report = drawdown_backtest([HOLDING], prices, as_of="2099-01-01", horizon=20)
        self.assertTrue(report["available"])
        self.assertGreater(report["realised_max_drawdown"], 0)
        self.assertLess(report["worst_step"], 0)

    def test_a_flat_book_has_no_drawdown(self):
        prices = {"AAA": _prices([100.0] * 60)}
        report = drawdown_backtest([HOLDING], prices, as_of="2099-01-01", horizon=20)
        self.assertEqual(report["realised_max_drawdown"], 0.0)

    def test_a_holding_with_no_history_says_so_instead_of_guessing(self):
        report = drawdown_backtest([HOLDING], {}, as_of="2099-01-01")
        self.assertFalse(report["available"])
        self.assertIn("no price history", report["why"])
