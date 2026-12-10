"""What reaches a filing document's text, and what the pull refuses to quote.

The pull reads a filing PDF with pdftotext, which returns letterhead, addresses, audit
recitals, regulation references and tables along with the business text. Every filter here
exists because the raw output put something in front of a judge that was verbatim and
useless: an audit-report opening as a bear case, a meeting schedule as a claim, a
registered-office block as a sentence.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import offline  # noqa: E402, F401 - clears any real key and fixes the working directory

from scripts.pull_nse_filings import _clean_pdf, _is_claim, _is_recital, _is_table  # noqa: E402

# The passage the live page shows as proof that a filing is quoted, not summarised.
ADVANCES = (
    "Agri Advances grew by 22.64% YoY followed by SME Advances growth of 21.97% YoY and "
    "Retail Personal Advances growth of 14.54%"
)
AUDIT = (
    "We have audited the accompanying standalone quarterly financial results of Tata Steel "
    "Limited for the quarter ended September 30, 2026, pursuant to Regulation 33 of the SEBI "
    "(Listing Obligations and Disclosure Requirements) Regulations, 2015"
)
SCHEDULE = (
    "Interactions Planned for December 2025 04:00 pm TCS Analyst Day 2025 Mumbai Physical "
    "Others December 19, 2025 07:30 pm TCS Annual Reception Mumbai Physical Others"
)
IDENTITY = "Corporate Identity Number L27100MH1907PLC000260, registered office at Mumbai 400001"


class Claims(unittest.TestCase):
    def test_the_advances_sentence_is_a_claim(self):
        self.assertTrue(_is_claim(ADVANCES))

    def test_a_percentage_is_not_a_time_of_day(self):
        # "22.64%" once matched a time pattern, which made the advances sentence a table
        self.assertFalse(_is_table(ADVANCES))

    def test_an_audit_recital_is_dropped(self):
        self.assertTrue(_is_recital(AUDIT))
        self.assertFalse(_is_claim(AUDIT))

    def test_a_recital_that_carries_a_business_number_is_kept(self):
        line = "We have audited the results, which show revenue of 1,204 crore for the quarter"
        self.assertFalse(_is_recital(line))
        self.assertTrue(_is_claim(line))

    def test_a_meeting_schedule_is_a_table_not_a_claim(self):
        self.assertTrue(_is_table(SCHEDULE))
        self.assertFalse(_is_claim(SCHEDULE))

    def test_a_registered_office_block_is_not_a_claim(self):
        self.assertFalse(_is_claim(IDENTITY))

    def test_a_heading_is_not_a_claim(self):
        self.assertFalse(_is_claim("Growth by Markets"))


class Cleaning(unittest.TestCase):
    def test_clean_pdf_keeps_the_claim_and_drops_the_recital(self):
        raw = (
            "Tata Steel Limited\nRegd. Office: Mumbai 400001\n\n"
            + AUDIT
            + "\n\n"
            + ADVANCES
            + "\n\nYours faithfully\n"
        )
        body = _clean_pdf(raw)
        self.assertIn("Agri Advances", body)
        self.assertNotIn("We have audited", body)
        self.assertNotIn("Yours faithfully", body)


if __name__ == "__main__":
    unittest.main()
