"""Accessibility evidence, checked with the standard library only.

These are automated static checks on the shipped page, not a substitute for a person
using a screen reader. What they prove is that the structure a screen reader needs is
present and that the CSS carries the focus, motion and forced-colour rules; what they
cannot prove is the experience. Stated that way on purpose.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

import offline  # noqa: F401 - clears any real key before anything else

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "conviction" / "web" / "index.html").read_text(encoding="utf-8")
SCRIPT = (ROOT / "conviction" / "web" / "app.js").read_text(encoding="utf-8")


class Structure(unittest.TestCase):
    def test_language_is_declared(self):
        self.assertRegex(PAGE, r'<html lang="[a-z]{2}"')

    def test_exactly_one_h1(self):
        self.assertEqual(len(re.findall(r"<h1[ >]", PAGE)), 1)

    def test_headings_do_not_skip_a_level(self):
        # only the static document, not the heading tags the script emits at runtime
        markup = re.sub(r"<script\b.*?</script>", "", PAGE, flags=re.S)
        levels = [int(m) for m in re.findall(r"<h([1-6])[ >]", markup)]
        previous = 0
        for level in levels:
            self.assertLessEqual(level, previous + 1, f"heading jumps to h{level}")
            previous = level

    def test_main_landmark_exists(self):
        # the exact opening tag, not a prefix: a change that drops the id has to fail here
        self.assertIn('<main id="main" tabindex="-1">', PAGE)

    def test_skip_link_points_at_the_main_landmark(self):
        match = re.search(r'<a class="skip" href="#([\w-]+)"', PAGE)
        self.assertIsNotNone(match, "no skip link")
        self.assertIn(f'id="{match.group(1)}"', PAGE)
        body_index = PAGE.index("<body>")
        skip_index = PAGE.index('class="skip"')
        header_index = PAGE.index("<header>")
        self.assertLess(skip_index, header_index)
        self.assertGreater(skip_index, body_index)

    def test_viewport_is_declared(self):
        self.assertIn('name="viewport"', PAGE)


class Forms(unittest.TestCase):
    def test_every_control_has_a_label(self):
        controls = re.findall(r"<(?:input|select|textarea)\b[^>]*>", PAGE)
        self.assertGreaterEqual(len(controls), 5)
        for control in controls:
            id_match = re.search(r'id="([\w-]+)"', control)
            self.assertIsNotNone(id_match, f"control without an id: {control[:60]}")
            control_id = id_match.group(1)
            self.assertRegex(
                PAGE, rf'<label for="{re.escape(control_id)}"', f"no label points at {control_id}"
            )

    def test_no_placeholder_only_fields(self):
        for control in re.findall(r"<input\b[^>]*>", PAGE):
            self.assertIn("id=", control)


class Tables(unittest.TestCase):
    def test_every_table_has_an_accessible_name(self):
        tables = re.findall(r"<table\b[^>]*>", PAGE)
        self.assertGreaterEqual(len(tables), 5)
        for table in tables:
            self.assertIn("aria-label=", table, f"table without a name: {table[:60]}")

    def test_every_header_cell_declares_its_scope(self):
        headers = re.findall(r"<th\b[^>]*>", PAGE)
        self.assertGreater(len(headers), 10)
        for header in headers:
            self.assertRegex(header, r'scope="(col|row)"')


class Css(unittest.TestCase):
    def test_focus_is_visible_for_keyboard_users(self):
        self.assertIn(":focus-visible", PAGE)
        self.assertIn("outline:3px solid", PAGE)

    def test_reduced_motion_is_respected(self):
        self.assertIn("@media (prefers-reduced-motion: reduce)", PAGE)

    def test_forced_colours_are_respected(self):
        self.assertIn("@media (forced-colors: active)", PAGE)


class NoInlineBehaviour(unittest.TestCase):
    def test_no_inline_event_handlers(self):
        for handler in ("onclick=", "onerror=", "onload=", "onsubmit="):
            for name, text in (("index.html", PAGE), ("app.js", SCRIPT)):
                self.assertNotIn(handler, text, f"{handler} in {name} would need unsafe-inline")


if __name__ == "__main__":
    unittest.main()
