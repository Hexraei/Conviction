"""The certified shortlist: p-values, the two step-up rules, the backtest and its controls."""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import offline  # noqa: F401 - clears any real key and fixes the working directory

from conviction import select as S


def panel(n_blocks=12, per=12, signal=0.0, seed=3):
    """Synthetic panel: outcome wins with probability 0.5 + signal * score (scores in [-1, 1])."""
    rng = random.Random(seed)
    blocks = []
    for _ in range(n_blocks):
        block = []
        for _ in range(per):
            s = rng.uniform(-1, 1)
            block.append((s, 1 if rng.random() < 0.5 + signal * s else 0))
        blocks.append(block)
    return blocks


class PValues(unittest.TestCase):
    def test_rank_formula(self):
        self.assertEqual(S.conformal_pvalues([1, 2, 3, 4], [0, 2.5, 10]), [1.0, 0.6, 0.2])

    def test_ties_count_against_the_name(self):
        self.assertEqual(S.conformal_pvalues([1, 1, 1], [1]), [1.0])

    def test_no_calibration_gives_one(self):
        self.assertEqual(S.conformal_pvalues([], [5.0]), [1.0])

    def test_smallest_p_is_one_over_n_plus_one(self):
        self.assertAlmostEqual(S.conformal_pvalues([0.0] * 9, [1.0])[0], 0.1)


class StepUp(unittest.TestCase):
    def test_bh_textbook_example(self):
        p = [0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205, 0.212, 0.216]
        self.assertEqual(S.benjamini_hochberg(p, 0.05), [0, 1])
        self.assertEqual(S.benjamini_hochberg(p, 0.5), [0, 1, 2, 3, 4, 5, 6, 7, 8, 9][:10])

    def test_largest_rank_wins_even_if_a_smaller_rank_fails(self):
        self.assertEqual(S.benjamini_hochberg([0.04, 0.04, 0.9], 0.1), [0, 1])

    def test_nothing_survives(self):
        self.assertEqual(S.benjamini_hochberg([0.2, 0.5, 0.9], 0.05), [])
        self.assertEqual(S.benjamini_hochberg([], 0.05), [])

    def test_by_is_never_more_generous_than_bh(self):
        rng = random.Random(1)
        for _ in range(200):
            p = [rng.random() ** 2 for _ in range(12)]
            self.assertTrue(set(S.benjamini_yekutieli(p, 0.2)) <= set(S.benjamini_hochberg(p, 0.2)))

    def test_order_of_input_does_not_matter(self):
        p = [0.01, 0.02, 0.5, 0.003]
        self.assertEqual(S.benjamini_hochberg(p, 0.1), [0, 1, 3])


class Backtest(unittest.TestCase):
    def test_embargo_hides_unresolved_blocks(self):
        blocks = [[(float(i), 0)] * 15 for i in range(6)]
        # horizon 20, step 10: blocks t-1 and t are unresolved at t, so t=4 sees blocks 0..2
        self.assertEqual(len(S.calibration_nulls(blocks, 4, 20, 10)), 45)
        self.assertEqual(S.calibration_nulls(blocks, 1, 20, 10), [])

    def test_dates_without_enough_history_are_not_scored(self):
        rows = S.backtest(panel(n_blocks=3), 20, 10, 0.5)
        self.assertEqual(rows, [])

    def test_perfect_signal_publishes_and_keeps_fdr_low(self):
        blocks = []
        rng = random.Random(5)
        for _ in range(14):
            block = [(rng.uniform(0, 1), 0) for _ in range(8)]
            block += [(rng.uniform(5, 6), 1) for _ in range(4)]
            blocks.append(block)
        summary = S.summarise(S.backtest(blocks, 20, 10, 0.1))
        self.assertGreater(summary["names_published"], 0)
        self.assertGreaterEqual(summary["names_published"], 4 * summary["dates_tested"])
        self.assertLessEqual(summary["realised_fdr"], 0.1)

    def test_pure_noise_holds_the_stated_rate(self):
        for seed in range(5):
            summary = S.summarise(S.backtest(panel(n_blocks=40, seed=seed), 20, 10, 0.2))
            self.assertLessEqual(summary["realised_fdr"], 0.2 + 0.1)

    def test_summary_of_nothing(self):
        self.assertIsNone(S.summarise([])["realised_fdr"])

    def test_backtest_never_peeks_at_the_tested_block(self):
        blocks = panel(n_blocks=10)
        flipped = [list(b) for b in blocks]
        flipped[7] = [(s, 1 - y) for s, y in flipped[7]]
        scores = [s for s, _ in blocks[7]]
        before = S.conformal_pvalues(S.calibration_nulls(blocks, 7, 20, 10), scores)
        after = S.conformal_pvalues(S.calibration_nulls(flipped, 7, 20, 10), scores)
        self.assertEqual(before, after)


class Controls(unittest.TestCase):
    def test_naive_top_k_breaches_on_noise(self):
        out = S.naive_top_k(panel(n_blocks=40), 20, 10, 3, 0.1)
        self.assertTrue(out["breaches_alpha"])
        self.assertEqual(out["names_published"], 3 * out["dates_tested"])

    def test_permutation_is_deterministic_for_a_seed(self):
        blocks = panel(n_blocks=12)
        a = S.permutation_control(blocks, 20, 10, 0.3, "bh", n_perm=20, seed=2)
        b = S.permutation_control(blocks, 20, 10, 0.3, "bh", n_perm=20, seed=2)
        self.assertEqual(a, b)
        self.assertEqual(a["permutations"], 20)

    def test_permutation_does_not_change_the_input(self):
        blocks = panel(n_blocks=8)
        copy = [list(b) for b in blocks]
        S.permutation_control(blocks, 20, 10, 0.3, "bh", n_perm=5)
        self.assertEqual(blocks, copy)


class Today(unittest.TestCase):
    def test_empty_shortlist_says_so(self):
        blocks = panel(n_blocks=12)
        out = S.shortlist(blocks, {f"A{i:02d}": 0.0 for i in range(12)}, 0.05)
        self.assertEqual(out["published"], [])
        self.assertIn("nothing published", out["verdict"])

    def test_a_clear_outlier_is_published(self):
        blocks = [[(float(i) / 10, 0) for i in range(12)] for _ in range(12)]
        scores = {"A01": 99.0, "A02": 0.0, "A03": 0.1}
        out = S.shortlist(blocks, scores, 0.3)
        self.assertEqual([r["company"] for r in out["published"]], ["A01"])
        self.assertIn("1 of 3", out["verdict"])

    def test_floor_matches_calibration_size(self):
        blocks = [[(0.0, 0)] * 12] * 3
        out = S.shortlist(blocks, {"A": 0.0}, 0.1)
        self.assertEqual(out["smallest_possible_p"], round(1 / 37, 4))

    def test_min_alpha_rule(self):
        blocks = [[(0.0, 0)] * 12] * 3  # 36 non-winners
        self.assertEqual(S._min_alpha(blocks, 12), round(12 / 37, 4))
        self.assertGreater(S._min_alpha(blocks, 12, "by"), S._min_alpha(blocks, 12))
        self.assertIsNone(S._min_alpha(blocks, 0))

    def test_section_states_scope_and_record(self):
        sec = S.build_section(panel(n_blocks=12), {"A": 0.0, "B": 1.0}, 20)
        self.assertIn("does_not_claim", sec)
        self.assertEqual(set(sec["walk_forward_record"]), {"0.05", "0.1", "0.2", "0.3"})
        self.assertEqual(len(sec["today"]), 4)


class OnTheShippedPanel(unittest.TestCase):
    """The figures the README quotes, recomputed here so they cannot drift."""

    @classmethod
    def setUpClass(cls):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sys.path.insert(0, os.path.join(root, "scripts"))
        import select_study

        cls.blocks = select_study.panel()

    def test_panel_size(self):
        self.assertEqual(sum(len(b) for b in self.blocks), 180)
        rows = S.backtest(self.blocks, 20, 10, 0.1)
        self.assertEqual(sum(r["tested"] for r in rows), 132)

    def test_never_publishes_at_or_below_alpha_point_three(self):
        for a in (0.05, 0.1, 0.2, 0.3):
            for proc in ("bh", "by"):
                s = S.summarise(S.backtest(self.blocks, 20, 10, a, proc))
                self.assertEqual(s["names_published"], 0)

    def test_publishes_at_alpha_half_with_bh(self):
        s = S.summarise(S.backtest(self.blocks, 20, 10, 0.5, "bh"))
        got = (s["dates_published"], s["names_published"], s["false_published"])
        self.assertEqual(got, (5, 13, 7))


if __name__ == "__main__":
    unittest.main()
