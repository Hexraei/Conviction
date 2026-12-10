"""The written limits and parameters must say what the code says.

A value in docs/LIMITS.md or docs/parameters/*.md is checked against the constant
it names, so a number cannot change in one place and not the other.
"""

from __future__ import annotations

import importlib
import inspect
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


class UnresolvedPin(Exception):
    """A parameter file names a setting this test cannot read out of the code."""


_CONFIG_REF = re.compile(r'config\.(\w+)\["(\w+)"\]')
_DEFAULT_REF = re.compile(r"(?:\w+\.)?(\w+)\.([a-z_]\w*)\((\w+)\)")
_ATTR_REF = re.compile(r"(?:\w+\.)?(\w+)\.([A-Za-z_]\w*)")
_LIMIT_REF = re.compile(r"MAX_[A-Z_]+")


def _is_path(token: str) -> bool:
    return "/" in token or token.endswith((".py", ".md", ".json"))


def _module(name: str, ref: str):
    if name == "config":
        return config
    if name == "inputs":
        return inputs
    try:
        return importlib.import_module(f"conviction.{name}")
    except ModuleNotFoundError as exc:
        raise UnresolvedPin(f"{ref}: there is no conviction/{name}.py") from exc


def _one_ref(ref: str):
    """Read one setting reference out of the code, or say why it cannot be read."""
    m = _CONFIG_REF.fullmatch(ref)
    if m:
        block, key = m.group(1), m.group(2)
        held = getattr(config, block, None)
        if not isinstance(held, dict) or key not in held:
            raise UnresolvedPin(f"{ref}: no such setting in conviction/config.py")
        return held[key]
    m = _DEFAULT_REF.fullmatch(ref)
    if m:
        module, fn_name, param = m.group(1), m.group(2), m.group(3)
        fn = getattr(_module(module, ref), fn_name, None)
        if not callable(fn):
            raise UnresolvedPin(f"{ref}: no function {fn_name} in conviction/{module}.py")
        named = inspect.signature(fn).parameters.get(param)
        if named is None or named.default is inspect.Parameter.empty:
            raise UnresolvedPin(f"{ref}: {fn_name} has no default for {param}")
        return named.default
    m = _LIMIT_REF.fullmatch(ref)
    if m:
        found = re.search(rf"^{ref}\s*=\s*(\d+)", TEST_LIMITS.read_text(encoding="utf-8"), re.M)
        if not found:
            raise UnresolvedPin(f"{ref}: not defined in tests/test_limits.py")
        return int(found.group(1))
    m = _ATTR_REF.fullmatch(ref)
    if m:
        module, name = m.group(1), m.group(2)
        held = getattr(_module(module, ref), name, None)
        if held is None:
            raise UnresolvedPin(f"{ref}: no {name} in conviction/{module}.py")
        return held
    raise UnresolvedPin(f"{ref}: not a reference this test can read")


def _resolve(setting: str) -> list:
    """Read every code reference on a Setting line, and refuse to guess at anything else.

    A Setting line is allowed to hold references, the word "and", and file paths. Any other
    word means the line states something this test cannot check, so it fails instead of
    quietly passing.
    """
    leftovers, refs = [], []
    for token in re.split(r"[\s,]+", setting.replace("`", " ")):
        token = token.strip()
        if not token or token in ("and", "in") or _is_path(token):
            continue
        try:
            refs.append(_one_ref(token))
        except UnresolvedPin:
            leftovers.append(token)
    if leftovers:
        raise UnresolvedPin(
            f"cannot read {', '.join(repr(t) for t in leftovers)} as a code reference"
        )
    if not refs:
        raise UnresolvedPin(f"the Setting line names no code reference: {setting.strip()!r}")
    return refs


def _stated_numbers(cell: str) -> list[float]:
    return [float(n.replace(",", "")) for n in re.findall(r"-?\d[\d,]*(?:\.\d+)?", cell)]


def _stated_weights(cell: str) -> dict[str, float]:
    weights = {}
    for part in cell.split(","):
        bits = part.split()
        if len(bits) != 2:
            raise UnresolvedPin(f"cannot read {part.strip()!r} as a feature weight")
        weights[bits[0]] = float(bits[1])
    return weights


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
        files = sorted(p for p in PARAMS.glob("*.md") if p.name != "README.md")
        unreadable, checked = [], 0
        for path in files:
            text = path.read_text(encoding="utf-8")
            setting = re.search(r"\*\*Setting:\*\* (.+)", text)
            value = re.search(r"\*\*Value:\*\* `([^`]+)`", text)
            self.assertTrue(setting and value, f"{path.name} is missing Setting or Value")
            try:
                held = _resolve(setting.group(1))
            except UnresolvedPin as exc:
                unreadable.append(f"{path.name}: {exc}")
                continue
            self._assert_stated(path.name, held, value.group(1))
            checked += 1
        self.assertEqual(
            unreadable,
            [],
            "a Setting line this test cannot read is not a pin: " + "; ".join(unreadable),
        )
        self.assertEqual(checked, len(files), "every parameter file must be checked, none skipped")

    def _assert_stated(self, name: str, held: list, cell: str) -> None:
        if len(held) == 1 and isinstance(held[0], dict):
            self.assertEqual(_stated_weights(cell), held[0], f"{name}: file and code disagree")
            return
        distinct: list[float] = []
        for value in held:
            if not distinct or float(value) != distinct[-1]:
                distinct.append(float(value))
        stated = _stated_numbers(cell)
        self.assertEqual(
            len(stated),
            len(distinct),
            f"{name}: file states {len(stated)} numbers, code holds {len(distinct)}: {distinct}",
        )
        for shown, actual in zip(stated, distinct, strict=True):
            self.assertAlmostEqual(
                shown, actual, places=9, msg=f"{name}: file says {shown}, code holds {actual}"
            )

    def test_an_unreadable_setting_fails_loudly(self):
        for bad in (
            "literal 0.2 in `fit_platt`",
            "`a_setting_that_is_not_code`",
            "no reference here",
        ):
            with self.assertRaises(UnresolvedPin):
                _resolve(bad)

    def test_the_index_states_the_value_each_file_states(self):
        index = (PARAMS / "README.md").read_text(encoding="utf-8")
        for path in sorted(PARAMS.glob("*.md")):
            if path.name == "README.md":
                continue
            value = re.search(r"\*\*Value:\*\* `([^`]+)`", path.read_text(encoding="utf-8"))
            self.assertIsNotNone(value, f"{path.name} is missing Value")
            row = re.search(
                rf"^\| `{re.escape(path.stem)}` \| `([^`]+)` \| \[{re.escape(path.name)}\]",
                index,
                re.M,
            )
            self.assertIsNotNone(row, f"{path.stem} has no row in docs/parameters/README.md")
            self.assertEqual(
                row.group(1),
                value.group(1),
                f"the index row for {path.stem} disagrees with its file",
            )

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
            if cells[1] in ("Value", "---") or set(cells[1]) == {"-"}:
                continue  # header or rule
            ref = re.fullmatch(r"`([^`]+)`", cells[2])
            self.assertIsNotNone(
                ref, f"the row for {cells[0]!r} names no code reference in the Constant column"
            )
            held = _one_ref(ref.group(1))
            self.assertAlmostEqual(
                _number(cells[1]),
                float(held),
                places=9,
                msg=f"LIMITS.md says {cells[0]} = {cells[1]}, code holds {held}",
            )
            rows += 1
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
