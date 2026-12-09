"""Enforced code limits, measured with the standard library only.

The limits are set at what the code passes today, so they hold the line rather than
aspire to a tidier shape nobody has time to reach tonight. Every run prints the
measured maximum beside the enforced limit, which is what makes the number in the
README checkable instead of decorative.

Run alone to see the table:

    python3 -m unittest tests.test_limits -v
"""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

import offline  # noqa: F401 - clears any real key before anything else

ROOT = Path(__file__).resolve().parents[1]
SOURCES = sorted((ROOT / "conviction").glob("*.py")) + [ROOT / "wsgi.py", ROOT / "api" / "index.py"]

# limit, in the same order the report prints them
MAX_FILE_LINES = 500  # measured 496 (conviction/manipulation.py)
MAX_FUNCTION_LINES = 120  # measured 114 (manipulation.screen)
MAX_COMPLEXITY = 35  # measured 32  (portfolio.build)
MAX_ARGUMENTS = 8  # measured 8   (certify._run_attack)


def complexity(node: ast.AST) -> int:
    """A McCabe-style count: one point per decision path through the function."""
    score = 1
    for child in ast.walk(node):
        if isinstance(
            child,
            (
                ast.If,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.ExceptHandler,
                ast.With,
                ast.AsyncWith,
                ast.Assert,
                ast.IfExp,
                ast.BoolOp,
                ast.comprehension,
            ),
        ):
            score += 1
    return score


def functions():
    """Yield (file, name, line, length, complexity, argument count) for every function."""
    for path in SOURCES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                length = (node.end_lineno or node.lineno) - node.lineno + 1
                args = len(node.args.posonlyargs) + len(node.args.args) + len(node.args.kwonlyargs)
                yield path.name, node.name, node.lineno, length, complexity(node), args


class CodeLimits(unittest.TestCase):
    def test_file_length(self):
        worst = max(SOURCES, key=lambda p: len(p.read_text(encoding="utf-8").splitlines()))
        measured = len(worst.read_text(encoding="utf-8").splitlines())
        print(
            f"\n  file length       {measured:>4} lines  (limit {MAX_FILE_LINES})  {worst.name}",
            file=sys.stderr,
        )
        for path in SOURCES:
            lines = len(path.read_text(encoding="utf-8").splitlines())
            self.assertLessEqual(lines, MAX_FILE_LINES, f"{path.name} is {lines} lines")

    def test_function_length(self):
        worst = max(functions(), key=lambda f: f[3])
        print(
            f"  function length   {worst[3]:>4} lines  (limit {MAX_FUNCTION_LINES})  "
            f"{worst[0]}:{worst[1]}",
            file=sys.stderr,
        )
        for name, fn, line, length, _, _ in functions():
            self.assertLessEqual(
                length, MAX_FUNCTION_LINES, f"{name}:{fn} at line {line} is {length} lines"
            )

    def test_function_complexity(self):
        worst = max(functions(), key=lambda f: f[4])
        print(
            f"  complexity        {worst[4]:>4}        (limit {MAX_COMPLEXITY})  "
            f"{worst[0]}:{worst[1]}",
            file=sys.stderr,
        )
        for name, fn, line, _, cx, _ in functions():
            self.assertLessEqual(cx, MAX_COMPLEXITY, f"{name}:{fn} at line {line} scores {cx}")

    def test_argument_count(self):
        worst = max(functions(), key=lambda f: f[5])
        print(
            f"  arguments         {worst[5]:>4}        (limit {MAX_ARGUMENTS})  "
            f"{worst[0]}:{worst[1]}",
            file=sys.stderr,
        )
        for name, fn, line, _, _, args in functions():
            self.assertLessEqual(
                args, MAX_ARGUMENTS, f"{name}:{fn} at line {line} takes {args} arguments"
            )


if __name__ == "__main__":
    unittest.main()
