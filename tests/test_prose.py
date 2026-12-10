"""A driver has to be something a person could read out loud.

The four fragments below are real quotes from the live pull that reached the page as the
desk's main reason for a name: two column headers, a form field and a pointer at a table.
They are pinned here so a looser rule cannot let them back in.
"""

from __future__ import annotations

import unittest

import offline  # noqa: F401 - clears any real key before anything else

from conviction.agents import EvidenceCard, driver_cards
from conviction.corpus import reads_as_prose

TABLE_HEADER = "QoQ YoY As on As on As on Key figures (₹ billion) Growth Growth"
FORM_FIELD = (
    "State under which Order No Order date Passing Authority Financial Year Name and details "
    "of the action taken Tax Interest Penalty Total Remarks communication committed notice is "
    "passed received Sec 74"
)
CAPS_ROW = "DEC'25 PERIOD LAST % GROWTH PERIOD LAST % GROWTH"
TABLE_POINTER = "Details of the litigation are provided in the table below:"

PROSE = (
    "The growth rate is better than the system growth rate yet again.",
    "In our view, this high level of spending will result in negative discretionary cash flow "
    "and delay deleveraging.",
)


def _card(quote: str, index: int = 0) -> EvidenceCard:
    return EvidenceCard(
        card_id=f"X-NSE-01#p0-{index:02d}",
        company="X",
        doc_id="X-NSE-01",
        passage_id="X-NSE-01#p0",
        date="2026-05-01",
        source="filing",
        kind="filing",
        reliability=0.9,
        quote=quote,
        span=(0, len(quote)),
        signal=1.0,
        topic="growth",
    )


class ReadsAsProse(unittest.TestCase):
    def test_a_table_header_is_not_a_driver(self):
        self.assertFalse(reads_as_prose(TABLE_HEADER))

    def test_a_form_field_is_not_a_driver(self):
        self.assertFalse(reads_as_prose(FORM_FIELD))

    def test_a_column_row_of_caps_is_not_a_driver(self):
        self.assertFalse(reads_as_prose(CAPS_ROW))

    def test_a_pointer_at_a_table_is_not_a_driver(self):
        self.assertFalse(reads_as_prose(TABLE_POINTER))

    def test_a_sentence_about_the_business_is_a_driver(self):
        for quote in PROSE:
            self.assertTrue(reads_as_prose(quote), quote)

    def test_a_short_fragment_is_not_a_driver(self):
        self.assertFalse(reads_as_prose("Revenue up 12% YoY."))


class DriverChoice(unittest.TestCase):
    def test_the_first_readable_card_leads(self):
        cards = [_card(TABLE_HEADER, 0), _card(PROSE[0], 1), _card(PROSE[1], 2)]
        chosen = driver_cards(cards, 5)
        self.assertEqual([c.quote for c in chosen], [PROSE[0], PROSE[1]])

    def test_the_limit_still_applies(self):
        cards = [_card(PROSE[0], i) for i in range(8)]
        self.assertEqual(len(driver_cards(cards, 5)), 5)

    def test_a_name_with_nothing_readable_keeps_its_cards(self):
        cards = [_card(TABLE_HEADER, 0), _card(CAPS_ROW, 1)]
        self.assertEqual([c.quote for c in driver_cards(cards, 5)], [TABLE_HEADER, CAPS_ROW])
