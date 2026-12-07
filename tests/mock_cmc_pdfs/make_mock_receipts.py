#!/usr/bin/env python3
"""Generate FAKE CMC-style trade confirmation PDFs for parser testing.

Usage:  uv run python tests/mock_cmc_pdfs/make_mock_receipts.py output_folder

tests/test_mock_receipts.py runs this automatically into a temporary folder.
Layout follows the position-based fake used in tests/test_cmc_pdf.py,
which approximates the redacted template. Every value is invented.
Each PDF is stamped "FAKE TEST DATA". expected.json lists what a correct
parser should return (or that it should reject the file).
"""
import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from reportlab.pdfgen import canvas

SCALE = 595 / 1194  # template screenshot pixels -> PDF points
CENT = Decimal("0.01")


def money(d):
    return f"${d:,.2f}"


def build(path, s):
    side = s["side"]
    c = canvas.Canvas(str(path), pagesize=(595, 842))

    def put(x, y, text, right=False):
        c.setFont("Helvetica", 8)
        draw = c.drawRightString if right else c.drawString
        draw((x - 5) * SCALE, 842 - (y - 4) * SCALE - 3, text)

    put(300, 60, "FAKE TEST DATA - not issued by CMC Markets")
    put(700, 105, s.get("heading", f"{side} CONFIRMATION"))
    if s.get("reprint"):
        put(700, 130, "REPRINT")
    put(165, 330, "TEST PERSON")
    put(165, 360, "1 FAKE STREET")
    put(827, 260, s.get("details_heading", f"{side} CONFIRMATION DETAILS"))
    for y, label, value in [
            (300, "Account No.", "0000000"),
            (334, "Confirmation No.", s["confirm"]),
            (368, "Transaction Date", s["trade_date"]),
            (402, "As at Date", s["trade_date"]),
            (436, "Settlement Date", s["settle_date"])]:
        put(818, y, label)
        put(950, y + 2, value)
    put(72, 563, "Financial Product")
    put(259, 564, s["ticker"])
    put(423, 564, s["issuer"])
    put(72, 600, "Issuer")
    for x, text in [(83, "QUANTITY"), (255, "PRICE"), (427, "CONSIDERATION"),
                    (627, "CONFIRMATION COMMENTS")]:
        put(x, 685, text)
    put(627, 719, "Order")
    put(730, 724, "Complete Order")
    put(627, 756, "Comments")
    put(730, 758, f"Av Price:{s['av_price']} {s['ccy']}. "
                  f"Rate:{s['rate']}. Exch")
    put(730, 780, "Fees:" + s["exch"])
    put(222, 1030, s["qty_text"], right=True)
    put(394, 1030, s["price_text"], right=True)
    put(568, 1030, s["cons_text"], right=True)
    put(627, 946, "REGISTRATION DETAILS")
    for y, text in [(985, "TEST PERSON"), (1084, "1 FAKE STREET")]:
        put(627, y, text)  # shares a row with Brokerage, on purpose
    total_label = ("Total Amount Payable: (AUD)" if side == "BUY"
                   else "Net Proceeds: (AUD)")
    for y, label, value in [
            (1085, "Brokerage", s["brokerage"]),
            (1122, "Misc Fees & Charges", s["misc"]),
            (1159, "Order Fee", s["order_fee"]),
            (1196, "Application Money", "$0.00"),
            (1233, "Total GST Payable", s["gst"]),
            (1286, s.get("total_label", total_label), s["total_text"])]:
        put(399, y, label, right=True)
        put(567, y - 2, value, right=True)
    c.showPage()
    # Page 2: terms & conditions filler (parser should ignore it)
    c.setFont("Helvetica", 8)
    c.drawString(40, 800, "FAKE TEST DATA - TERMS AND CONDITIONS PLACEHOLDER")
    for i in range(12):
        c.drawString(40, 770 - i * 14,
                     f"{i + 1}. Lorem ipsum placeholder clause for testing only.")
    if s.get("second_trade_page"):
        c.drawString(40, 560, "Total Amount Payable: (AUD) $1.00")
    c.save()


def scenario(name, side, ticker, issuer, qty, av_price, rate, *,
             brokerage="0.00", misc="0.00", order_fee="0.00", gst="0.00",
             exch="0", trade_date="05/01/2026", settle_date="07/01/2026",
             confirm="99999999", ccy="USD", expect="pass", note="", **extra):
    qty, av, fx = Decimal(qty), Decimal(av_price), Decimal(rate)
    fees = Decimal(brokerage) + Decimal(misc) + Decimal(order_fee)
    cons = (qty * av * fx).quantize(CENT, ROUND_HALF_UP)
    price_aud = (cons / qty).quantize(Decimal("0.0001"), ROUND_HALF_UP)
    total = cons + fees if side == "BUY" else cons - fees
    s = {
        "name": name, "side": side, "ticker": ticker, "issuer": issuer,
        "av_price": f"{av:.4f}", "rate": f"{fx:.6f}", "ccy": ccy,
        "qty_text": f"{qty:,}", "price_text": f"{price_aud:,.4f}",
        "cons_text": money(cons), "brokerage": money(Decimal(brokerage)),
        "misc": money(Decimal(misc)), "order_fee": money(Decimal(order_fee)),
        "gst": money(Decimal(gst)), "exch": exch, "confirm": confirm,
        "trade_date": trade_date, "settle_date": settle_date,
        "total_text": money(total), **extra,
    }
    sym, mkt = ticker.split(":")
    s["expected"] = {
        "expect": expect, "note": note, "side": side,
        "confirmation_number": confirm, "ticker": sym, "market": mkt,
        "issuer": issuer, "quantity": str(qty), "price_aud": str(price_aud),
        "consideration": str(cons), "average_price": f"{av:.4f}",
        "price_currency": ccy, "fx_rate": f"{fx:.6f}",
        "exchange_fees": exch, "brokerage": brokerage, "misc_fees": misc,
        "order_fee": order_fee, "total_gst": gst,
        "settlement_amount": str(Decimal(s["total_text"][1:].replace(",", ""))),
        "cash_flow_aud": str(-total if side == "BUY" else total),
    }
    return s


SCENARIOS = [
    # ---- should parse ----
    scenario("01_buy_single_share_no_fees", "BUY", "XYZ:US", "EXAMPLE CORP",
             "1", "100.0000", "1.500000",
             note="Simplest case, mirrors your first sample"),
    scenario("02_buy_multi_share_brokerage", "BUY", "ABCD:US",
             "EXAMPLE HOLDINGS INC", "25", "42.1375", "1.523410",
             brokerage="11.00", confirm="99990002",
             trade_date="12/02/2026", settle_date="14/02/2026",
             note="Non-zero brokerage, price rounding across 25 units"),
    scenario("03_buy_large_qty_commas", "BUY", "QQQZ:US",
             "SAMPLE INDEX FUND TRUST", "1200", "9.8765", "1.498201",
             brokerage="19.95", confirm="99990003",
             trade_date="03/03/2026", settle_date="05/03/2026",
             note="Thousands separators in quantity and dollar amounts"),
    scenario("04_buy_gst_included_in_brokerage", "BUY", "MNOP:US",
             "TEST INDUSTRIES LTD", "10", "55.5000", "1.455500",
             brokerage="11.00", gst="1.00", confirm="99990004",
             trade_date="20/04/2026", settle_date="22/04/2026",
             note="GST shown separately but already inside brokerage"),
    scenario("05_sell_with_exch_fee", "SELL", "XYZ:US", "EXAMPLE CORP",
             "5", "143.0040", "1.388784", misc="0.02", exch="0.0205",
             confirm="99990005", trade_date="11/05/2026",
             settle_date="13/05/2026",
             note="Exch Fees matches Misc Fees; deducted once"),
    scenario("06_sell_brokerage_reprint", "SELL", "ABCD:US",
             "EXAMPLE HOLDINGS INC", "25", "47.9900", "1.510022",
             brokerage="11.00", misc="0.03", exch="0.0310",
             confirm="99990006", trade_date="15/06/2026",
             settle_date="17/06/2026", reprint=True,
             note="Sell with brokerage and REPRINT marker"),
    # ---- should be rejected ----
    scenario("90_reject_total_mismatch", "BUY", "XYZ:US", "EXAMPLE CORP",
             "3", "100.0000", "1.500000", confirm="99990090",
             expect="reject", note="Total is $10 too high",
             total_text="$460.00"),
    scenario("91_reject_exch_fee_not_in_misc", "BUY", "XYZ:US",
             "EXAMPLE CORP", "2", "100.0000", "1.500000", exch="5",
             confirm="99990091", expect="reject",
             note="Exch Fees 5 not reflected in Misc Fees"),
    scenario("92_reject_heading_label_disagree", "BUY", "XYZ:US",
             "EXAMPLE CORP", "1", "100.0000", "1.500000",
             confirm="99990092", expect="reject",
             details_heading="SELL CONFIRMATION DETAILS",
             note="SELL heading with Total Amount Payable label"),
    scenario("93_reject_settle_before_trade", "BUY", "XYZ:US",
             "EXAMPLE CORP", "1", "100.0000", "1.500000",
             confirm="99990093", trade_date="07/01/2026",
             settle_date="05/01/2026", expect="reject",
             note="Settlement date earlier than transaction date"),
    scenario("94_reject_second_trade_page", "BUY", "XYZ:US",
             "EXAMPLE CORP", "1", "100.0000", "1.500000",
             confirm="99990094", second_trade_page=True, expect="reject",
             note="Page 2 also contains trade totals"),
    scenario("95_reject_missing_confirmation", "BUY", "XYZ:US",
             "EXAMPLE CORP", "1", "100.0000", "1.500000", confirm="",
             expect="reject", note="Blank confirmation number"),
]


def write_all(out):
    """Write every scenario's PDF to out. Returns {file name: expected}."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    expected = {}
    for s in SCENARIOS:
        build(out / f"{s['name']}.pdf", s)
        expected[f"{s['name']}.pdf"] = s["expected"]
    return expected


def main(argv):
    if len(argv) != 2:
        print("usage: uv run python tests/mock_cmc_pdfs/make_mock_receipts.py "
              "output_folder", file=sys.stderr)
        return 2
    out = Path(argv[1])
    expected = write_all(out)
    (out / "expected.json").write_text(json.dumps(expected, indent=2))
    print(f"wrote {len(SCENARIOS)} PDFs + expected.json to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
