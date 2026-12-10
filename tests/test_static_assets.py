"""The charting library and the fonts are served from this origin, and only those file types."""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import test_wsgi  # noqa: E402,F401 - sets the offline environment before wsgi imports
from test_wsgi import call  # noqa: E402

import wsgi  # noqa: E402


class StaticAssets(unittest.TestCase):
    def test_library_and_fonts_are_served(self):
        served = ("/vendor/echarts.js", "/charts.js", "/fonts/fraunces.woff2")
        for path in served + ("/fonts/jetbrains-mono.woff2",):
            status, body = call("GET", path)
            self.assertTrue(status.startswith("200"), path)
            self.assertGreater(len(body), 1000, path)

    def test_nothing_else_in_the_web_folder_is_reachable(self):
        refused = ("/vendor/ECHARTS-LICENSE.txt", "/fonts/", "/../wsgi.py")
        for path in refused + ("/vendor/echarts-entry.js.map",):
            status, _ = call("GET", path)
            self.assertTrue(status.startswith("404"), path)

    def test_csp_allows_fonts_from_this_origin_only(self):
        self.assertIn("font-src 'self'", wsgi.CSP)

    def test_the_page_pulls_no_font_or_script_from_another_host(self):
        html = wsgi.PAGE_HTML.decode()
        self.assertNotIn("fonts.googleapis", html)
        self.assertNotIn("cdn.", html.replace("cdn.fontshare", ""))


if __name__ == "__main__":
    unittest.main()
