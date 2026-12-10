"""The Manipulation tab's two routes: the script, and the engine's results file as the seam."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import test_wsgi  # noqa: E402,F401 - sets the offline environment before wsgi imports
from test_wsgi import call  # noqa: E402

import wsgi  # noqa: E402


class ManipulationRoutes(unittest.TestCase):
    def test_script_is_served(self):
        status, body = call("GET", "/manipulation.js")
        self.assertTrue(status.startswith("200"))
        self.assertIn(b"/api/manipulation", body)

    def test_absent_results_are_a_404_with_no_numbers(self):
        old = wsgi.MANIP_JSON
        wsgi.MANIP_JSON = os.path.join(tempfile.mkdtemp(), "manipulation.json")
        try:
            status, body = call("GET", "/api/manipulation")
        finally:
            wsgi.MANIP_JSON = old
        self.assertTrue(status.startswith("404"))
        self.assertNotIn(b"caught", body)

    def test_published_results_are_served_as_written(self):
        path = os.path.join(tempfile.mkdtemp(), "manipulation.json")
        payload = {"corpus": {"documents": 1}, "detectors": [], "cases": [], "limits": []}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        old = wsgi.MANIP_JSON
        wsgi.MANIP_JSON = path
        try:
            status, body = call("GET", "/api/manipulation")
        finally:
            wsgi.MANIP_JSON = old
        self.assertTrue(status.startswith("200"))
        self.assertEqual(json.loads(body), payload)


if __name__ == "__main__":
    unittest.main()
