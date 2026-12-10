"""The written limits and parameters must say what the code says.

A value in docs/LIMITS.md or docs/parameters/*.md is checked against the constant
it names, so a number cannot change in one place and not the other.
"""

from __future__ import annotations

import collections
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


LIVE_OUT = ROOT / "outputs" / "live"
LIVE_DATA = ROOT / "data" / "live"

# dataset file -> the word the README uses for that kind of document
LIVE_FILES = {
    "filings.jsonl": "filings",
    "news.jsonl": "news",
    "macro.jsonl": "macro",
    "social.jsonl": "social",
}
COUNT_WORDS = {
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
}


def readme_text() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def run_meta() -> dict:
    return json.loads((LIVE_OUT / "run_meta.json").read_text(encoding="utf-8"))


def live_docs(name: str) -> list[dict]:
    path = LIVE_DATA / name
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def docs_by_kind() -> collections.Counter:
    return collections.Counter({label: len(live_docs(name)) for name, label in LIVE_FILES.items()})


def claims_by_kind() -> collections.Counter:
    """Which kind of document each published claim quotes."""
    kind = {}
    for name, label in LIVE_FILES.items():
        for doc in live_docs(name):
            kind[doc["doc_id"]] = label
    verified = json.loads((LIVE_OUT / "citations.json").read_text(encoding="utf-8"))["verified"]
    return collections.Counter(kind.get(claim["doc_id"], "unknown") for claim in verified)


def suite_size() -> int:
    """What the suite will run, counted the way `unittest discover` counts it."""
    pattern = re.compile(r"^[ \t]*def test_", re.M)
    files = (ROOT / "tests").glob("test_*.py")
    return sum(len(pattern.findall(f.read_text(encoding="utf-8"))) for f in files)


class ReadmeFigures(unittest.TestCase):
    """The figures a judge can check in README.md are read back from the artifacts that own them.

    A run that is rebuilt, or a limit that moves, fails here instead of shipping a stale
    number. A figure still waiting on a rebuild is a `{{TOKEN}}` placeholder in the README,
    and nothing here reads it.
    """

    def says(self, phrase: str, where: str) -> None:
        self.assertTrue(phrase in readme_text(), f"README no longer says {phrase!r} ({where})")

    def test_bundle_counts_match_the_pull(self):
        meta = run_meta()
        counts = docs_by_kind()
        self.says(f"{meta['dataset']['companies']} NSE names", "the pull's company count")
        self.says(f"{meta['dataset']['documents']:,} documents", "the pull's document count")
        self.says(
            f"{counts['filings']:,} filings, {counts['news']:,} news, {counts['macro']:,} macro",
            "the pull's split by kind",
        )
        self.says(meta["as_of"], "the pull's as_of date")
        self.assertEqual(
            counts["filings"] + counts["news"] + counts["macro"] + counts["social"],
            meta["dataset"]["documents"],
            "the pull's document count is not the sum of the files the README describes",
        )

    def test_policy_figures_match_config(self):
        limits = config.LIMITS
        self.says(f"{round(limits['max_position'] * 100)}% per name", "config.LIMITS")
        self.says(f"{round(limits['max_sector'] * 100)}% per sector", "config.LIMITS")
        self.says(f"{round(limits['min_cash'] * 100)}% cash floor", "config.LIMITS")
        drawdown = f"{round(limits['max_drawdown'] * 100)}% estimated drawdown trigger"
        self.says(drawdown, "config.LIMITS")
        self.says(f"at most {limits['max_names']} names", "config.LIMITS")
        self.says(
            f"up to {config.BUDGET['max_docs_per_company']} documents per company", "config.BUDGET"
        )
        self.says(f"{config.FORECAST['horizon_days']} trading days", "config.FORECAST")

    def test_attack_and_stress_counts_match_the_artifacts(self):
        certificate = json.loads((LIVE_OUT / "certificate.json").read_text(encoding="utf-8"))
        classes = len(certificate["companies"][0]["attacks"])
        self.says(f"{COUNT_WORDS.get(classes, classes)} attack classes", "certificate.json")
        book = json.loads((LIVE_OUT / "portfolio.json").read_text(encoding="utf-8"))
        scenarios = len(book["stress_tests"])
        self.says(f"{COUNT_WORDS.get(scenarios, scenarios)} stress scenarios", "portfolio.json")

    def test_news_is_described_as_the_citation_table_shows_it(self):
        """If no claim quotes a news item, the README has to say so, and the other way round."""
        cites_news = claims_by_kind()["news"] > 0
        says_it_does_not = "No published claim quotes a news item" in readme_text()
        self.assertEqual(
            cites_news,
            not says_it_does_not,
            "README and outputs/live/citations.json disagree about whether news carries a claim",
        )

    def test_test_count_matches_the_suite(self):
        self.says(f"{suite_size()} tests", "the size of this suite")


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
