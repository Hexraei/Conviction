"""The homepage is the default view at the root, ahead of the tabs, and it types no figure."""

from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
import test_wsgi  # noqa: E402,F401 - sets the offline environment before wsgi imports
from test_wsgi import call  # noqa: E402

WEB = Path(__file__).resolve().parent.parent / "conviction" / "web"
PAGE = (WEB / "index.html").read_text(encoding="utf-8")
HOME_JS = (WEB / "home.js").read_text(encoding="utf-8")
APP = (WEB / "app.js").read_text(encoding="utf-8")
TABS = ("forecast", "debate", "shock", "certify", "plain", "evidence", "manipulation")


class Homepage(unittest.TestCase):
    def test_root_serves_the_homepage_and_its_script(self):
        status, body = call("GET", "/")
        self.assertTrue(status.startswith("200"))
        self.assertIn(b'id="sec-home"', body)
        self.assertIn(b'<script type="module" src="home.js"></script>', body)
        status, js = call("GET", "/home.js")
        self.assertTrue(status.startswith("200"))
        self.assertGreater(len(js), 500)

    def test_display_font_is_self_hosted(self):
        status, body = call("GET", "/fonts/archivo-black.woff2")
        self.assertTrue(status.startswith("200"))
        self.assertTrue(body.startswith(b"wOF2"))
        self.assertIn('url("fonts/archivo-black.woff2")', PAGE)
        self.assertNotIn("googleapis", PAGE)

    def test_home_is_the_default_view_and_every_tab_still_resolves(self):
        self.assertIn('showView(location.hash.replace("#", "") || "home")', APP)
        views = re.search(r"const VIEWS = \[(.*?)\]", APP).group(1)
        for name in ("home",) + TABS + ("how", "data", "help"):
            self.assertIn(f'"{name}"', views)
            if name != "home":
                self.assertIn(f'data-view="{name}"', PAGE) if name in TABS else None
        for name in TABS:
            self.assertIn(f'data-tab="{name}"', PAGE)

    def test_six_criteria_link_to_tabs_that_exist(self):
        block = PAGE[PAGE.index('id="crit"'):PAGE.index("What you can run")]
        crits = re.findall(r'data-crit="(\w+)"', block)
        self.assertEqual(
            crits, ["forecast", "citations", "manipulation", "risk", "ux", "engineering"]
        )
        for href in re.findall(r'class="proof" href="#(\w+)"', PAGE):
            self.assertIn(href, TABS + ("how", "data", "help"))

    def test_no_figure_is_typed_into_the_home_markup(self):
        home = PAGE[PAGE.index('id="sec-home"'):PAGE.index('id="sec-verdict"')]
        visible = re.sub(r"&#?\w+;", " ", re.sub(r"<[^>]+>", " ", home))
        visible = visible.replace("weight 20", "").replace("weight 15", "").replace("weight 10", "")
        self.assertEqual(re.findall(r"\d", visible), [])

    def test_the_wordmark_and_motion_rules(self):
        self.assertRegex(
            PAGE,
            r"\.wordmark \{[^}]*font:400 clamp\(64px,13vw,168px\)/\.85 \"Archivo Black\"",
        )
        self.assertIn("animation:shimmer 1.6s linear infinite", PAGE)
        for banned in ("IntersectionObserver", "typewriter", "confetti", "parallax", "spring"):
            self.assertNotIn(banned, HOME_JS + PAGE)
        self.assertIn("prefers-reduced-motion", HOME_JS)

    def test_the_four_tables_stack_on_a_phone(self):
        for table in ("pf", "drill-cases", "drill-shocks", "ct"):
            self.assertRegex(PAGE, rf'<table id="{table}"[^>]*class="[^"]*\bstack\b')


if __name__ == "__main__":
    unittest.main()
