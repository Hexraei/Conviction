"""The calibration band: Wilson interval, small-bucket refusal, bucket lookup, committed table."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import offline  # noqa: F401 - clears any real key and fixes the working directory

from conviction.band import band_for, band_table, bucket_index, wilson

POINTS = Path(__file__).resolve().parents[1] / "outputs" / "live" / "calibration_points.json"


class Band(unittest.TestCase):
    def test_wilson_known_values(self):
        # 90% Wilson interval for 50 of 100 is 0.4188-0.5812 (z = 1.6449)
        lo, hi = wilson(50, 100)
        self.assertAlmostEqual(lo, 0.4188, places=3)
        self.assertAlmostEqual(hi, 0.5812, places=3)
        lo, hi = wilson(0, 20)  # stays inside [0, 1]
        self.assertAlmostEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.1192, places=3)  # z^2 / (n + z^2)
        self.assertAlmostEqual(wilson(20, 20)[1], 1.0)
        with self.assertRaises(ValueError):
            wilson(0, 0)

    def test_small_bucket_gives_no_interval(self):
        table = band_table([(0.55, 1)] * 19 + [(0.15, 0)] * 30)
        band = band_for(0.55, table)
        self.assertIsNone(band["interval"])
        self.assertIn("too few calls to give an interval", band["text"])
        self.assertIsNotNone(band_for(0.15, table)["interval"])

    def test_bucket_edges(self):
        self.assertEqual(bucket_index(0.0), 0)
        self.assertEqual(bucket_index(1.0), 9)
        self.assertEqual(bucket_index(0.5), 5)
        table = band_table([(0.0, 0)] * 25 + [(1.0, 1)] * 25)
        self.assertEqual(band_for(0.0, table)["n"], 25)
        self.assertEqual(band_for(1.0, table)["observed_rate"], 1.0)

    def test_text_names_sample_and_window(self):
        calls = [(0.45, i % 2, f"2026-0{1 + i % 9}-01") for i in range(40)]
        text = band_for(0.45, band_table(calls))["text"]
        self.assertIn("bucket 0.40-0.50: observed 50% of 40 calls, 90% interval", text)
        self.assertIn("from 2026-01-01 to 2026-09-01", text)

    def test_committed_points_table_sums_to_observations(self):
        doc = json.loads(POINTS.read_text(encoding="utf-8"))
        table = band_table([tuple(p) for p in doc["points"]])
        self.assertEqual(table["observations"], doc["n"])
        self.assertEqual(sum(r["n"] for r in table["buckets"]), doc["n"])
        self.assertEqual(sum(r["hits"] for r in table["buckets"]), sum(y for _, y in doc["points"]))
        for r in table["buckets"]:
            self.assertEqual("interval" in r, r["n"] >= table["min_calls"])


if __name__ == "__main__":
    unittest.main()
