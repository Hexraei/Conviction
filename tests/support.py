"""Make the suite independent of the directory it is started from.

Imported by `offline` (which every test module imports first). It puts the repo root on
`sys.path`, makes it the working directory so the relative paths the desk itself uses
(`data/stub`, `outputs`, the page) resolve, and points the hosted app at absolute paths
so nothing a test writes lands in the tracked `outputs/` or `data/`.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUB = ROOT / "data" / "stub"
PAGE = ROOT / "conviction" / "web" / "index.html"
OUTPUTS = ROOT / "outputs"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

_SCRATCH = tempfile.mkdtemp(prefix="conviction-tests-")
os.environ.setdefault("CONVICTION_DATASET", str(STUB))
os.environ.setdefault("CONVICTION_OUT", _SCRATCH)
os.environ.setdefault("CONVICTION_FEED", os.path.join(_SCRATCH, "feed_extra.jsonl"))
