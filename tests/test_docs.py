"""The written limits and parameters must say what the code says.

A value in docs/LIMITS.md or docs/parameters/*.md is checked against the constant
it names, so a number cannot change in one place and not the other.
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import offline  # noqa: E402, F401 - clears any real key and fixes the working directory

from conviction import config, inputs  # noqa: E402

PARAMS = ROOT / "docs" / "parameters"
LIMITS_DOC = ROOT / "docs" / "LIMITS.md"
TEST_LIMITS = ROOT / "tests" / "test_limits.py"
CONFIG_BLOCKS = ("LIMITS", "FORECAST", "EVIDENCE", "BUDGET", "MANIPULATION")


def _number(text: str) -> float:
    return float(text.replace(",", "").replace("`", "").split()[0])


def _constant(ref: str):
    """Resolve `config.LIMITS["max_position"]`, `inputs.MAX_TEXT_CHARS` or a test_limits name."""
    ref = ref.strip("` ")
    m = re.fullmatch(r'config\.(\w+)\["(\w+)"\]', ref)
    if m:
        return getattr(config, m.group(1))[m.group(2)]
    m = re.fullmatch(r"inputs\.(\w+)", ref)
    if m:
        return getattr(inputs, m.group(1))
    m = re.fullmatch(r"(MAX_\w+)", ref)
    if m:
        found = re.search(
            rf"^{m.group(1)}\s*=\s*(\d+)", TEST_LIMITS.read_text(encoding="utf-8"), re.M
        )
        return int(found.group(1)) if found else None
    return None


class ParameterFiles(unittest.TestCase):
    def test_every_config_setting_has_a_file(self):
        have = {p.stem for p in PARAMS.glob("*.md")}
        for block in CONFIG_BLOCKS:
            for key, value in getattr(config, block).items():
                if isinstance(value, (int, float)):
                    self.assertIn(
                        key, have, f"config.{block}[{key!r}] has no file in docs/parameters/"
                    )

    def test_each_file_states_the_value_the_code_holds(self):
        checked = 0
        for path in sorted(PARAMS.glob("*.md")):
            if path.name == "README.md":
                continue
            text = path.read_text(encoding="utf-8")
            setting = re.search(r"\*\*Setting:\*\* (.+)", text)
            value = re.search(r"\*\*Value:\*\* `([^`]+)`", text)
            self.assertTrue(setting and value, f"{path.name} is missing Setting or Value")
            held = _constant(setting.group(1))
            if held is None:
                continue  # a literal inside a function: stated, not importable
            self.assertAlmostEqual(
                _number(value.group(1)),
                float(held),
                places=9,
                msg=f"{path.name}: file says {value.group(1)}, code holds {held}",
            )
            checked += 1
        self.assertGreaterEqual(checked, 20)

    def test_the_index_lists_every_file(self):
        index = (PARAMS / "README.md").read_text(encoding="utf-8")
        for path in PARAMS.glob("*.md"):
            if path.name != "README.md":
                self.assertIn(f"({path.name})", index, f"{path.name} is not in the index")


class LimitsPage(unittest.TestCase):
    def test_every_cap_on_the_page_matches_the_code(self):
        rows = 0
        for line in LIMITS_DOC.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not line.startswith("|") or len(cells) < 3:
                continue
            for i, cell in enumerate(cells):
                held = _constant(cell) if re.fullmatch(r"`[^`]+`", cell) else None
                if held is None or i == 0:
                    continue
                shown = _number(cells[1])
                self.assertAlmostEqual(
                    shown,
                    float(held),
                    places=9,
                    msg=f"LIMITS.md says {cells[0]} = {cells[1]}, code holds {held}",
                )
                rows += 1
                break
        self.assertGreaterEqual(
            rows, 14, "LIMITS.md should list the portfolio, budget, input and code caps"
        )


class TestCountInDocs(unittest.TestCase):
    """The test count the docs quote is the number discovery finds, not a number from last week."""

    def test_readme_proof_and_architecture_quote_the_real_count(self):
        count = unittest.TestLoader().discover(str(ROOT / "tests")).countTestCases()
        for name, needle in (
            ("README.md", f"# {count} tests"),
            ("docs/PROOF.md", f"`Ran {count} tests`"),
            ("docs/ARCHITECTURE.md", f"the {count} tests"),
        ):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn(needle, text, f"{name} must say {count} tests: {needle!r}")


class ShockEvidencePage(unittest.TestCase):
    """docs/shock-evidence.md states the limit of the bound and quotes the committed bounds."""

    @classmethod
    def setUpClass(cls):
        text = (ROOT / "docs" / "shock-evidence.md").read_text(encoding="utf-8")
        cls.page = " ".join(text.split())
        cls.shocks = json.loads((ROOT / "outputs" / "shocks.json").read_text(encoding="utf-8"))

    def test_the_first_paragraph_says_what_the_bound_covers(self):
        self.assertIn(
            "The bound below covers six attack classes only, and the five held names only.",
            self.page,
        )

    def test_every_committed_bound_sentence_is_quoted(self):
        for name, result in self.shocks.items():
            self.assertIn(
                result["bound"]["sentence"], self.page, f"{name} bound sentence is not on the page"
            )

    def test_a_shock_without_a_bound_says_so_in_words(self):
        without = [r for r in self.shocks.values() if not r["bound"]["available"]]
        self.assertTrue(without, "the committed run should keep one shock with no bound")
        self.assertIn("| no number |", self.page)


if __name__ == "__main__":
    unittest.main()
