"""A remembered verdict has to leave the document as the first screening left it."""

import unittest

from conviction.adapter import Doc
from conviction.manipulation import clear_screen_memo, screen


def _filing() -> Doc:
    return Doc(
        doc_id="X-FIL-1",
        date="2026-01-01",
        kind="filing",
        source="nse",
        title="Annual report",
        text="The economy is expected to grow on domestic demand­driven structure.",
        company="X",
    )


class ScreenMemoTests(unittest.TestCase):
    def test_repeat_screening_still_removes_hidden_characters(self):
        clear_screen_memo()
        first, again = _filing(), _filing()
        screen([first])
        screen([again])  # answered from the memo
        self.assertNotIn("­", first.text)
        self.assertEqual(again.text, first.text)
        self.assertEqual(again.extra, first.extra)


if __name__ == "__main__":
    unittest.main()
