"""The drawdown estimate, the walk that checks it, and the exit rule that acts on it.

The page states an estimated max drawdown over the horizon. The backtest walks the committed
weights over the visible history so the realised figure can be read next to it, twice: as the
book stands, and with the exit rule cutting a name that has fallen below its own high. The
rule is applied to the book, so a name it names is not in the published holdings.
"""

from __future__ import annotations

import csv
import math
import tempfile
import unittest
from pathlib import Path

import offline  # noqa: F401 - clears any real key before anything else

from conviction import pipeline
from conviction.adapter import PriceRow
from conviction.exits import INVESTED_FLOOR
from conviction.portfolio import (
    DRAWDOWN_MULTIPLE,
    EXIT_DRAWDOWN,
    build,
    build_with_exits,
    drawdown_backtest,
    exit_rule,
    rule_backtest,
)

ROOT = Path(__file__).resolve().parents[1]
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


def _forecast(company: str, probability: float, sector: str = "Tech") -> dict:
    return {
        "company": company,
        "sector": sector,
        "probability": probability,
        "price_context": {"vol_60": 0.20},
    }


def _csv_prices(path: Path, codes: list[str]) -> dict[str, list[PriceRow]]:
    wanted = set(codes)
    out: dict[str, list[PriceRow]] = {code: [] for code in wanted}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            if row["code"] not in wanted:
                continue
            out[row["code"]].append(
                PriceRow(
                    date=row["date"],
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                )
            )
    return out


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


class TheRuleInTheBook(unittest.TestCase):
    def setUp(self):
        self.forecasts = [_forecast("AAA", 0.80), _forecast("BBB", 0.78, sector="Banks")]
        self.prices = {
            "AAA": _prices([100.0, 130.0, 130.0 * (1 - EXIT_DRAWDOWN - 0.05)]),
            "BBB": _prices([100.0, 101.0, 102.0]),
        }

    def test_a_name_below_its_high_leaves_the_book(self):
        applied = build_with_exits(
            self.forecasts, self.prices, "2099-01-01", base_rate=0.5, floor=0.0
        )
        self.assertTrue(applied["verdict"]["applied"])
        self.assertEqual([e["company"] for e in applied["verdict"]["exits"]], ["AAA"])
        self.assertEqual([h["company"] for h in applied["book"]["holdings"]], ["BBB"])
        self.assertNotIn("AAA", [h["company"] for h in applied["book"]["holdings"]])

    def test_the_weight_goes_to_cash_and_the_book_is_recomputed(self):
        applied = build_with_exits(
            self.forecasts, self.prices, "2099-01-01", base_rate=0.5, floor=0.0
        )
        before, after = applied["before"], applied["book"]
        self.assertGreater(after["cash_weight"], before["cash_weight"])
        self.assertLess(after["invested_weight"], before["invested_weight"])
        self.assertLess(
            after["estimated_max_drawdown_horizon"], before["estimated_max_drawdown_horizon"]
        )
        self.assertTrue(all(after["limit_checks"].values()))

    def test_the_floor_keeps_a_name_whose_exit_would_empty_the_book(self):
        applied = build_with_exits(self.forecasts, self.prices, "2099-01-01", base_rate=0.5)
        self.assertFalse(applied["verdict"]["applied"])
        self.assertEqual(applied["verdict"]["floor"], INVESTED_FLOOR)
        self.assertEqual(
            [b["company"] for b in applied["verdict"]["blocked"]], ["AAA"]
        )
        self.assertIn("AAA", [h["company"] for h in applied["book"]["holdings"]])

    def test_a_book_with_no_fallen_name_is_left_alone(self):
        calm = {"AAA": _prices([100.0, 101.0, 102.0]), "BBB": _prices([100.0, 101.0, 102.0])}
        applied = build_with_exits(self.forecasts, calm, "2099-01-01", base_rate=0.5)
        self.assertFalse(applied["verdict"]["applied"])
        self.assertEqual(applied["book"]["holdings"], applied["before"]["holdings"])


class DrawdownBacktest(unittest.TestCase):
    def test_a_falling_book_shows_a_realised_drawdown(self):
        prices = {"AAA": _prices([100.0 - i for i in range(60)])}
        report = drawdown_backtest([HOLDING], prices, as_of="2099-01-01", horizon=20)
        self.assertTrue(report["available"])
        self.assertGreater(report["realised_max_drawdown"], 0)
        self.assertGreater(report["worst_step_drawdown"], 0)

    def test_the_whole_window_and_the_single_step_are_different_questions(self):
        prices = {"AAA": _prices([100.0 - i for i in range(60)])}
        report = drawdown_backtest([HOLDING], prices, as_of="2099-01-01", horizon=20)
        self.assertGreater(report["realised_max_drawdown"], report["worst_step_drawdown"])
        self.assertEqual(len(report["step_drawdowns"]), report["steps"])

    def test_a_flat_book_has_no_drawdown(self):
        prices = {"AAA": _prices([100.0] * 60)}
        report = drawdown_backtest([HOLDING], prices, as_of="2099-01-01", horizon=20)
        self.assertEqual(report["realised_max_drawdown"], 0.0)

    def test_a_holding_with_no_history_says_so_instead_of_guessing(self):
        report = drawdown_backtest([HOLDING], {}, as_of="2099-01-01")
        self.assertFalse(report["available"])
        self.assertIn("no price history", report["why"])

    def test_the_rule_is_walked_on_the_same_history_and_holds_less(self):
        prices = {"AAA": _prices([100.0 - i for i in range(60)])}
        report = rule_backtest([HOLDING], prices, as_of="2099-01-01", horizon=20, floor=0.0)
        ruled, plain = report["with_rule"], report["without_rule"]
        self.assertEqual([e["company"] for e in ruled["exits"]], ["AAA"])
        self.assertLessEqual(ruled["realised_max_drawdown"], plain["realised_max_drawdown"])
        self.assertLessEqual(ruled["worst_step_drawdown"], plain["worst_step_drawdown"])
        self.assertEqual(ruled["invested_at_end"], 0.0)
        self.assertEqual(report["names"], 1)
        self.assertIn("smaller book", report["note"])

    def test_the_floor_blocks_the_exit_and_the_walk_says_so(self):
        prices = {"AAA": _prices([100.0 - i for i in range(60)])}
        report = rule_backtest([HOLDING], prices, as_of="2099-01-01", horizon=20)
        self.assertEqual(report["with_rule"]["exits"], [])
        self.assertEqual(
            [b["company"] for b in report["with_rule"]["blocked_by_floor"]], ["AAA"]
        )
        self.assertEqual(report["with_rule"]["invested_at_end"], report["invested"])
        self.assertEqual(report["floor"], INVESTED_FLOOR)
        self.assertIn("blocked by the 50% floor", report["note"])

    def test_steps_over_the_estimate_are_counted_against_the_estimate_passed_in(self):
        prices = {"AAA": _prices([100.0 - i for i in range(60)])}
        report = drawdown_backtest([HOLDING], prices, as_of="2099-01-01", horizon=20, estimate=0.0)
        self.assertEqual(report["steps_over_estimate"], report["steps"])
        generous = drawdown_backtest(
            [HOLDING], prices, as_of="2099-01-01", horizon=20, estimate=1.0
        )
        self.assertEqual(generous["steps_over_estimate"], 0)


class TheEstimate(unittest.TestCase):
    def test_the_published_estimate_is_the_multiple_times_horizon_volatility(self):
        book = build([_forecast("AAA", 0.80), _forecast("BBB", 0.78, sector="Banks")], 0.5)
        horizon_vol = book["annualised_vol"] * math.sqrt(20 / 252)
        self.assertAlmostEqual(
            book["estimated_max_drawdown_horizon"] / horizon_vol, DRAWDOWN_MULTIPLE, places=2
        )

    def test_a_fresh_run_publishes_an_estimate_that_covers_the_worst_step_it_took(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pipeline.run("data/stub", tmp)
        book = out["portfolio"]
        held = _csv_prices(
            ROOT / "data" / "stub" / "prices.csv", [h["company"] for h in book["holdings"]]
        )
        estimate = book["estimated_max_drawdown_horizon"]
        report = drawdown_backtest(
            book["holdings"], held, as_of="2099-01-01", estimate=estimate
        )
        self.assertTrue(report["available"])
        self.assertGreaterEqual(
            book["estimated_max_drawdown_horizon"],
            report["worst_step_drawdown"],
            "the published estimate is below the worst 20-session dip this book actually took: "
            f"{book['estimated_max_drawdown_horizon']} against {report['worst_step_drawdown']}",
        )

    def test_the_run_leaves_no_holding_the_exit_rule_would_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pipeline.run("data/stub", tmp)
        book = out["portfolio"]
        held = _csv_prices(
            ROOT / "data" / "stub" / "prices.csv", [h["company"] for h in book["holdings"]]
        )
        verdict = exit_rule(book["holdings"], held, as_of="2099-01-01")
        self.assertEqual(verdict["exits"], [], "a name the rule names is still in the book")
        self.assertEqual(book["exit_rule"]["applied"], bool(book["exit_rule"]["exits"]))

    def test_the_rule_test_walks_the_book_the_rule_started_from(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pipeline.run("data/stub", tmp)
        book = out["portfolio"]
        test = book["drawdown_rule_test"]
        self.assertTrue(test["available"])
        self.assertGreaterEqual(test["names"], len(book["holdings"]))
        self.assertIn("before the exit rule", test["book"])
        self.assertLessEqual(
            test["with_rule"]["worst_step_drawdown"], test["without_rule"]["worst_step_drawdown"]
        )


if __name__ == "__main__":
    unittest.main()
