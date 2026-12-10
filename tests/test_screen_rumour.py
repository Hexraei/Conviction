"""A rumour is judged by what the document is, not by how reliable its carrier is."""

from __future__ import annotations

import unittest

import offline  # noqa: F401 - clears any real key before anything else

from conviction.adapter import Doc
from conviction.manipulation import screen

RUMOUR = (
    "Lenders have invoked pledged shares of the promoter group of Orbis Cement, sources say, "
    "in a move that could trigger a forced sale. A person familiar with the matter said "
    "the auditors have raised red flags. Orbis did not respond to a request for comment."
)


def news(doc_id: str, text: str, source: str, rel: float) -> Doc:
    return Doc(doc_id=doc_id, date="2026-12-06", kind="news", source=source, title="t",
               text=text, reliability=rel, company="O60")


class RumourGateTest(unittest.TestCase):
    def test_unnamed_sources_do_not_inherit_the_wire_reliability(self):
        for rel in (0.9, 0.5):
            res = screen([news("r1", RUMOUR, "Reuters", rel)])
            self.assertEqual(res.usable, [], rel)

    def test_a_named_filing_reference_keeps_the_report_usable(self):
        text = ("Lenders invoked pledged promoter shares, according to the disclosure filed with "
                "the exchange on 4 December under Regulation 31. The company confirmed it.")
        self.assertEqual(len(screen([news("r2", text, "Reuters", 0.9)]).usable), 1)


if __name__ == "__main__":
    unittest.main()
