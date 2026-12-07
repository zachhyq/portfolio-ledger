"""Runs the CMC parser over the fake receipts in tests/mock_cmc_pdfs.

The PDFs are generated into a temporary folder; none are kept in the repo.
"""
import json
import tempfile
import unittest
from pathlib import Path

from investment_tracker.parsers.cmc_pdf import ParseError, parse_pdf
from tests.mock_cmc_pdfs.make_mock_receipts import write_all

EXPECTED_JSON = Path(__file__).parent / "mock_cmc_pdfs" / "expected.json"
SKIP = ("expect", "note")

# Each reject file must fail for its own reason, not some other check
REJECT_REASONS = {
    "90_reject_total_mismatch.pdf": "settlement amount",
    "91_reject_exch_fee_not_in_misc.pdf": "exchange fees don't match",
    "92_reject_heading_label_disagree.pdf": "Net Proceeds",
    "93_reject_settle_before_trade.pdf": "settlement is before transaction",
    "94_reject_second_trade_page.pdf": "later page",
    "95_reject_missing_confirmation.pdf": "confirmation number",
}


class MockReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        cls.expected = write_all(cls.folder)

    def test_expected_json_is_current(self):
        self.assertEqual(json.loads(EXPECTED_JSON.read_text()), self.expected,
                         "expected.json is stale: regenerate it")

    def test_every_reject_has_a_reason(self):
        rejects = {n for n, e in self.expected.items() if e["expect"] == "reject"}
        self.assertEqual(rejects, set(REJECT_REASONS))

    def test_pass_files(self):
        for name, expected in self.expected.items():
            if expected["expect"] != "pass":
                continue
            result = parse_pdf(self.folder / name)
            for field, value in expected.items():
                if field in SKIP:
                    continue
                with self.subTest(file=name, field=field):
                    self.assertEqual(str(result[field]), value)

    def test_reject_files(self):
        for name, reason in REJECT_REASONS.items():
            with self.subTest(file=name):
                with self.assertRaises(ParseError) as caught:
                    parse_pdf(self.folder / name)
                self.assertIn(reason, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
