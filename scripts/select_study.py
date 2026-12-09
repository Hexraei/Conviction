"""Reproduces every figure quoted for conviction/select.py.

    python3 scripts/select_study.py            # prints the study, writes docs/select_study.json

Same panel as the pipeline: screened and admitted documents, walk-forward every 10 sessions.
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from conviction import select  # noqa: E402
from conviction.adapter import load_dataset  # noqa: E402
from conviction.corpus import Corpus, chunk_document  # noqa: E402
from conviction.forecast import walk_forward_blocks  # noqa: E402
from conviction.manipulation import screen  # noqa: E402
from conviction.pipeline import _admit_documents  # noqa: E402


def panel(dataset: str = os.path.join(ROOT, "data", "stub")):
    adapter = load_dataset(dataset)
    admitted, _, _ = _admit_documents(screen(adapter.docs()).usable)
    corpus = Corpus([p for d in admitted for p in chunk_document(d)])
    companies = list(adapter.companies())
    return walk_forward_blocks(adapter, corpus, companies, adapter.as_of(), 20)


def main() -> None:
    blocks = panel()
    result = select.study(blocks, horizon=20)
    path = os.path.join(ROOT, "docs", "select_study.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1)
        fh.write("\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
