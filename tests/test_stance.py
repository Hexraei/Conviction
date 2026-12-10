import unittest

from conviction.stance import EVIDENCE_MARGIN, band_stance, stance_from_balance


class Stance(unittest.TestCase):
    def test_a_bear_that_out_argues_the_bull_is_never_constructive(self):
        for p in (0.3, 0.5, 0.58, 0.7, 0.95):
            for balance in (-0.51, -1.0, -3.0):
                self.assertNotEqual(stance_from_balance(balance, p), "constructive", (p, balance))

    def test_a_tie_falls_to_the_probability_band(self):
        for p in (0.3, 0.5, 0.65):
            self.assertEqual(stance_from_balance(0.0, p), band_stance(p))
            self.assertEqual(stance_from_balance(EVIDENCE_MARGIN - 0.01, p), band_stance(p))

    def test_a_lead_never_contradicts_the_side_of_fifty_percent(self):
        self.assertEqual(stance_from_balance(2.0, 0.4), "neutral")
        self.assertEqual(stance_from_balance(-2.0, 0.6), "neutral")
        self.assertEqual(stance_from_balance(2.0, 0.55), "constructive")
        self.assertEqual(stance_from_balance(-2.0, 0.45), "cautious")


if __name__ == "__main__":
    unittest.main()
