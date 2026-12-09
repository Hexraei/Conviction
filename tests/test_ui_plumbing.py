"""What the terminal page needs from the server and the static export."""
import json
import os
import tempfile
import unittest

from conviction import export, pipeline, shock


class Plumbing(unittest.TestCase):
    def test_certificate_is_read_when_present_and_empty_otherwise(self):
        self.assertEqual(export.read_certificate(tempfile.mkdtemp()), {})
        self.assertIn("companies", export.read_certificate("outputs"))

    def test_a_bad_preset_is_refused_with_the_valid_names(self):
        with self.assertRaises(shock.ShockError) as ctx:
            export.run_shock("data/stub", "nonsense")
        self.assertIn("macro", str(ctx.exception))

    def test_a_static_export_carries_certificate_and_the_three_shocks(self):
        out = tempfile.mkdtemp()
        run = pipeline.run("data/stub", out)
        with open(os.path.join(out, "certificate.json"), "w") as fh:
            json.dump({"companies": [], "fragility_range": [0, 0]}, fh)
        path = export.export(run, out, tempfile.mkdtemp())
        html = open(path, encoding="utf-8").read()
        blob = json.loads(html.split("window.__DATA__=", 1)[1].split(";window.__STATIC__", 1)[0].replace("<\\/", "</"))
        self.assertEqual(sorted(blob["shocks"]), ["fraud", "macro", "poison"])
        self.assertIn("certificate", blob)


if __name__ == "__main__":
    unittest.main()
