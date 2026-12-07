"""Run: uv run python -m unittest discover -s tests -t .

Builds a plainly fake, unbranded PDF with text placed like the template.
"""
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from reportlab.pdfgen import canvas

from investment_tracker.parsers.cmc_pdf import ParseError, parse_pdf

SCALE = 595 / 1194  # screenshot pixels to PDF points


def make_pdf(path, side="BUY", **changes):
    total_label = {"BUY": "Total Amount Payable: (AUD)",
                   "SELL": "Net Proceeds: (AUD)"}[side]
    v = {"qty": "3", "price": "150.0000", "cons": "$450.00",
         "brokerage": "$11.00", "misc": "$0.00", "gst": "$0.00",
         "total": {"BUY": "$461.00", "SELL": "$439.00"}[side],
         "exch": "0", "confirm": "99999999", "heading": side, **changes}
    c = canvas.Canvas(str(path), pagesize=(595, 842))

    def put(x, y, text, right=False):
        c.setFont("Helvetica", 8)
        draw = c.drawRightString if right else c.drawString
        draw((x - 5) * SCALE, 842 - (y - 4) * SCALE - 3, text)

    put(300, 60, "FAKE TEST DATA - not issued by CMC Markets")
    put(700, 105, side + " CONFIRMATION")
    put(165, 330, "TEST PERSON")
    put(165, 360, "1 FAKE STREET")
    put(827, 260, v["heading"] + " CONFIRMATION DETAILS")
    for y, label, value in [
            (300, "Account No.", "0000000"),
            (334, "Confirmation No.", v["confirm"]),
            (368, "Transaction Date", "05/01/2026"),
            (402, "As at Date", "05/01/2026"),
            (436, "Settlement Date", "07/01/2026")]:
        put(818, y, label)
        put(950, y + 2, value)
    put(72, 563, "Financial Product")
    put(259, 564, "XYZ:US")
    put(423, 564, "EXAMPLE CORP")
    put(72, 600, "Issuer")
    for x, text in [(83, "QUANTITY"), (255, "PRICE"), (427, "CONSIDERATION"),
                    (627, "CONFIRMATION COMMENTS")]:
        put(x, 685, text)
    put(627, 719, "Order")
    put(730, 724, "Complete Order")
    put(627, 756, "Comments")
    put(730, 758, "Av Price:100.0000 USD. Rate:1.500000. Exch")
    put(730, 780, "Fees:" + v["exch"])
    put(222, 1030, v["qty"], right=True)
    put(394, 1030, v["price"], right=True)
    put(568, 1030, v["cons"], right=True)
    put(627, 946, "REGISTRATION DETAILS")
    for y, text in [(985, "TEST PERSON"), (1084, "1 FAKE STREET")]:
        put(627, y, text)  # shares a row with Brokerage, on purpose
    for y, label, value in [
            (1085, "Brokerage", v["brokerage"]),
            (1122, "Misc Fees & Charges", v["misc"]),
            (1159, "Order Fee", "$0.00"),
            (1196, "Application Money", "$0.00"),
            (1233, "Total GST Payable", v["gst"]),
            (1286, total_label, v["total"])]:
        put(399, y, label, right=True)
        put(567, y - 2, value, right=True)
    c.save()


class PdfTests(unittest.TestCase):
    def parse(self, side="BUY", **changes):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fake.pdf"
            make_pdf(path, side, **changes)
            return parse_pdf(path)

    def test_buy(self):
        r = self.parse("BUY")
        self.assertEqual(
            (r["side"], r["ticker"], r["issuer"], r["quantity"],
             r["settlement_amount"], r["cash_flow_aud"],
             str(r["settlement_date"])),
            ("BUY", "XYZ", "EXAMPLE CORP", Decimal("3"),
             Decimal("461.00"), Decimal("-461.00"), "2026-01-07"))

    def test_sell(self):
        r = self.parse("SELL")
        self.assertEqual(
            (r["side"], r["quantity"], r["brokerage"],
             r["settlement_amount"], r["cash_flow_aud"]),
            ("SELL", Decimal("3"), Decimal("11.00"),
             Decimal("439.00"), Decimal("439.00")))

    def test_exchange_fees_counted_once(self):
        for side, total in (("BUY", "$450.02"), ("SELL", "$449.98")):
            with self.subTest(side):
                r = self.parse(side, brokerage="$0.00", misc="$0.02",
                               exch="0.0205", total=total)
                self.assertEqual(r["settlement_amount"],
                                 Decimal(total.lstrip("$")))

    def test_gst(self):
        cases = [("BUY", "$461.00", "included in fees"),
                 ("BUY", "$462.00", "added to fees"),
                 ("SELL", "$439.00", "included in fees"),
                 ("SELL", "$438.00", "added to fees")]
        for side, total, expected in cases:
            with self.subTest(side=side, total=total):
                r = self.parse(side, gst="$1.00", total=total)
                self.assertEqual(r["gst_treatment"], expected)

    def test_private_details_not_returned(self):
        for side in ("BUY", "SELL"):
            output = str(self.parse(side))
            for secret in ("TEST PERSON", "FAKE STREET", "0000000"):
                self.assertNotIn(secret, output)

    def test_failures(self):
        changes = [{"total": "$999.00"}, {"price": "151.0000"},
                   {"exch": "5"}, {"confirm": ""}, {"brokerage": ""},
                   {"heading": "OTHER"}]
        for side in ("BUY", "SELL"):
            for change in changes:
                with self.subTest(side=side, **change), \
                        self.assertRaises(ParseError):
                    self.parse(side, **change)

    def test_fee_sign_must_match_side(self):
        for side, wrong in (("BUY", "$439.00"), ("SELL", "$461.00")):
            with self.subTest(side), self.assertRaises(ParseError):
                self.parse(side, total=wrong)

    def test_heading_and_total_label_must_agree(self):
        with self.assertRaises(ParseError):
            self.parse("BUY", heading="SELL")


if __name__ == "__main__":
    unittest.main()
