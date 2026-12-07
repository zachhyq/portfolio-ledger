#!/usr/bin/env python3
"""Parse a CMC Markets BUY or SELL confirmation PDF using label positions.

Usage:  uv run python -m investment_tracker.parsers.cmc_pdf receipt.pdf
Needs pdfplumber. Runs locally.
"""
import json
import re
import sys
from datetime import date, datetime
from decimal import Decimal

import pdfplumber

from investment_tracker.models import Trade, TxnType

PRICE_RE = re.compile(
    r"Av Price:\s*([\d,]+\.\d+)\s+([A-Z]{3})\.\s*Rate:\s*(\d+\.\d+)")
DATE_FORMATS = ("%d/%m/%Y", "%d/%m/%y", "%d %b %Y", "%d %B %Y",
                "%d-%b-%Y", "%d-%B-%Y")
CENT = Decimal("0.01")

ROW_TOLERANCE = 6  # points between the vertical centres of a label and value
NUM_RE = re.compile(r"\$?[\d,]+(?:\.\d+)?")
MONEY_RE = re.compile(r"\$[\d,]+\.\d{2}")
TICKER_RE = re.compile(r"([A-Z0-9]+):([A-Z]{2})")
EXCH_FEES_RE = re.compile(r"Exch\s+Fees:\s*([\d,]+(?:\.\d+)?)")
AMOUNT_LABELS = {
    "brokerage": "Brokerage",
    "misc_fees": "Misc Fees & Charges",
    "order_fee": "Order Fee",
    "application_money": "Application Money",
    "total_gst": "Total GST Payable",
}
FEE_FIELDS = ("brokerage", "misc_fees", "order_fee", "application_money")

# Everything that differs between the two kinds of confirmation.
# fee_sign: fees are added to a buy and taken from a sale.
# cash_sign: money leaves you on a buy and comes to you on a sale.
SIDES = {
    "BUY": {"total_label": "Total Amount Payable: (AUD)",
            "fee_sign": 1, "cash_sign": -1},
    "SELL": {"total_label": "Net Proceeds: (AUD)",
             "fee_sign": -1, "cash_sign": 1},
}


class ParseError(ValueError):
    pass


def number(text):
    return Decimal(text.replace(",", ""))


def only_one(items, field):
    if len(items) != 1:
        raise ParseError(f"{field}: expected 1 match, found {len(items)}")
    return items[0]


def parse_date(raw):
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            pass
    raise ParseError("date: unrecognised or invalid date")


def to_json(result):
    def encode(value):
        if isinstance(value, (Decimal, date)):
            return str(value)
        raise TypeError("unsupported type")
    return json.dumps(result, default=encode, indent=2)


def detect_side(text):
    """BUY or SELL, from the details heading on page 1."""
    found = [side for side in SIDES
             if re.search(rf"\b{side}\s+CONFIRMATION\s+DETAILS\b", text)]
    return only_one(found, "buy or sell heading")


def validate(r):
    qty, px, fx = r["quantity"], r["average_price"], r["fx_rate"]
    if qty <= 0 or px <= 0 or fx <= 0:
        raise ParseError("quantity, price and rate must be above zero")

    # Allow for the printed price and rate having been rounded
    def half_step(d):
        return Decimal(1).scaleb(d.as_tuple().exponent) / 2

    tolerance = CENT + qty * (half_step(px) * fx + half_step(fx) * px)
    foreign = qty * px
    aud = foreign * fx  # ASSUMPTION: rate is AUD per 1 foreign unit

    if abs(r["consideration"] - aud) <= tolerance:
        r["consideration_currency"] = "AUD"
        consideration_aud = r["consideration"]
    elif abs(r["consideration"] - foreign) <= qty * half_step(px) + CENT:
        r["consideration_currency"] = r["price_currency"]
        consideration_aud = aud
    else:
        raise ParseError("check failed: consideration vs quantity x price")

    # ASSUMPTION: all fees in the table are in AUD
    fees = sum(r[k] for k in FEE_FIELDS)
    allowed = CENT if r["consideration_currency"] == "AUD" else tolerance
    sign = SIDES[r["side"]]["fee_sign"]
    # Fees implied by the total: total - consideration for a buy,
    # consideration - total for a sale
    implied = sign * (r["settlement_amount"] - consideration_aud)
    gap = implied - fees
    gst = r["total_gst"]
    included = abs(gap) <= allowed
    added = abs(gap - gst) <= allowed
    if gst == 0 and included:
        r["gst_treatment"] = "no GST"
    elif included and not added:
        r["gst_treatment"] = "included in fees"
    elif added and not included:
        r["gst_treatment"] = "added to fees"
    else:
        raise ParseError("check failed: settlement amount (or GST unclear)")


def middle(box):
    return (box["top"] + box["bottom"]) / 2


class Page:
    def __init__(self, page):
        self.page = page
        self.words = page.extract_words()

    def label(self, text):
        # Case-sensitive. Spaces may vary in width.
        pattern = r"\s+".join(map(re.escape, text.split()))
        return only_one(self.page.search(pattern), f"label '{text}'")

    def right_of(self, text):
        """Words on the label's row, to its right, left to right."""
        label = self.label(text)
        row = [w for w in self.words
               if w["x0"] >= label["x1"] - 1
               and abs(middle(w) - middle(label)) <= ROW_TOLERANCE]
        return [w["text"] for w in sorted(row, key=lambda w: w["x0"])]

    def date_after(self, text):
        return parse_date(" ".join(self.right_of(text)))

    def amount_after(self, text):
        # First "$" value only: other boxes share some of these rows
        words = self.right_of(text)
        if not words or not MONEY_RE.fullmatch(words[0]):
            raise ParseError(f"no amount beside '{text}'")
        return number(words[0].lstrip("$"))

    def trade_row(self):
        """Quantity, price, consideration: left column, above Brokerage."""
        top = self.label("QUANTITY")["bottom"]
        bottom = self.label("Brokerage")["top"]
        edge = self.label("CONFIRMATION COMMENTS")["x0"] - 5
        found = sorted((w for w in self.words
                        if w["top"] > top and w["bottom"] < bottom
                        and w["x1"] < edge), key=lambda w: w["x0"])
        if (len(found) != 3
                or not all(NUM_RE.fullmatch(w["text"]) for w in found)
                or max(map(middle, found)) - min(map(middle, found))
                > ROW_TOLERANCE):
            raise ParseError("trade table: expected one row of 3 numbers")
        return [number(w["text"].lstrip("$")) for w in found]

    def right_column_text(self):
        start = self.label("CONFIRMATION COMMENTS")
        end = self.label("REGISTRATION DETAILS")  # stop before private data
        box = (start["x0"] - 5, start["bottom"],
               self.page.width, end["top"])
        return " ".join((self.page.crop(box).extract_text() or "").split())


def parse_pdf(path):
    with pdfplumber.open(path) as pdf:
        first = pdf.pages[0]
        text = first.extract_text() or ""
        if "CMC Markets" not in text:
            raise ParseError("not recognised as a CMC Markets confirmation")
        side = detect_side(text)
        for later in pdf.pages[1:]:
            later_text = later.extract_text() or ""
            if any(s["total_label"] in later_text for s in SIDES.values()):
                raise ParseError("a later page also holds trade details")
        page = Page(first)

        confirmation = " ".join(page.right_of("Confirmation No."))
        if not re.fullmatch(r"[A-Za-z0-9/-]+", confirmation):
            raise ParseError("confirmation number: missing or unexpected")

        product = page.right_of("Financial Product")
        ticker = TICKER_RE.fullmatch(product[0]) if product else None
        if not ticker or len(product) < 2:
            raise ParseError("financial product: unexpected format")

        comments = page.right_column_text()
        price = only_one(list(PRICE_RE.finditer(comments)),
                         "average price and rate")
        exch = only_one(list(EXCH_FEES_RE.finditer(comments)),
                        "exchange fees")
        quantity, price_aud, consideration = page.trade_row()
        result = {
            "broker": "CMC Markets",
            "side": side,
            "confirmation_number": confirmation,
            "trade_date": page.date_after("Transaction Date"),
            "as_at_date": page.date_after("As at Date"),
            "settlement_date": page.date_after("Settlement Date"),
            "ticker": ticker[1],
            "market": ticker[2],
            "issuer": " ".join(product[1:]),
            "quantity": quantity,
            "price_aud": price_aud,
            "consideration": consideration,
            "average_price": number(price[1]),
            "price_currency": price[2],
            "fx_rate": number(price[3]),
            "exchange_fees": number(exch[1]),
            **{key: page.amount_after(label)
               for key, label in AMOUNT_LABELS.items()},
            "settlement_amount": page.amount_after(SIDES[side]["total_label"]),
        }

    if result["settlement_date"] < result["trade_date"]:
        raise ParseError("dates: settlement is before transaction")
    # "Exch Fees" in the comments appears to be part of Misc Fees in the
    # table (one non-zero sample), so it is never added a second time.
    if (result["exchange_fees"] != 0
            and abs(result["misc_fees"] - result["exchange_fees"]) >= CENT):
        raise ParseError("exchange fees don't match misc fees: review by hand")
    validate(result)
    if result["consideration_currency"] != "AUD":
        raise ParseError("consideration is not in AUD as expected")
    # The table price appears to be rounded, so allow half a cent per unit
    if abs(quantity * price_aud - consideration) > CENT + quantity * CENT / 2:
        raise ParseError("check failed: quantity x AUD price")
    result["cash_flow_aud"] = (SIDES[result["side"]]["cash_sign"]
                               * result["settlement_amount"])
    return result


def to_trade(result):
    """The standard trade record for a parse_pdf result."""
    if result["application_money"] != 0:
        # An IPO payment, not a fee; no sample yet
        raise ParseError("application money is not zero: review by hand")
    try:
        return Trade(
            side=TxnType(result["side"]),
            broker=result["broker"],
            broker_ref=result["confirmation_number"],
            trade_date=result["trade_date"],
            settlement_date=result["settlement_date"],
            ticker=result["ticker"],
            market=result["market"],
            instrument_name=result["issuer"],
            quantity=result["quantity"],
            price=result["average_price"],
            price_currency=result["price_currency"],
            fx_rate=result["fx_rate"],
            brokerage=result["brokerage"],
            other_fees=result["misc_fees"] + result["order_fee"],
            gst=result["total_gst"],
            cash_aud=result["cash_flow_aud"],
        )
    except (TypeError, ValueError) as error:
        raise ParseError(f"standard record: {error}") from None


def parse_trade(path):
    """Parse a CMC confirmation into the standard trade record."""
    return to_trade(parse_pdf(path))


def main(argv):
    if len(argv) != 2:
        print("usage: uv run python -m investment_tracker.parsers.cmc_pdf receipt.pdf",
              file=sys.stderr)
        return 2
    try:
        print(to_json(parse_pdf(argv[1])))
    except ParseError as error:
        print(f"PARSE FAILED: {error}", file=sys.stderr)
        return 1
    except Exception as error:  # never echo file contents in a traceback
        print(f"could not read the PDF ({type(error).__name__})",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
