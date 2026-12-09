"""PROMPTS.md must be the prompts the code sends, not a copy that drifted."""

import os
import sys
import unittest

import offline  # noqa: F401 - clears any real key before anything else

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "docs"))

import build_prompts  # noqa: E402


class PromptsDoc(unittest.TestCase):
    def test_doc_matches_the_code(self):
        path = os.path.join(ROOT, "docs", "PROMPTS.md")
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(
                fh.read(),
                build_prompts.build(),
                "docs/PROMPTS.md is stale: run python3 docs/build_prompts.py",
            )


if __name__ == "__main__":
    unittest.main()
