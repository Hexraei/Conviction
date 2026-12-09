"""Keep the test suite offline, whatever the shell happens to have exported.

Import this first in every test module. A developer with a real key in their
environment would otherwise spend quota on every test run, and the suite would stop
being reproducible for a judge with no key at all.
"""

import os

import support  # noqa: F401 - repo root on sys.path, working directory, scratch output paths

for _name in ("CONVICTION_API_KEY", "CONVICTION_API_KEY_2"):
    os.environ[_name] = ""
os.environ["CONVICTION_CACHE_DIR"] = ""
