"""Saving trades to the ledger. Fake trades, temporary encrypted databases."""
import hashlib
import secrets
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from investment_tracker.models import Trade, TxnType
from investment_tracker.parsers.cmc_pdf import (ParseError, parse_pdf,
                                                parse_trade, to_trade)
from investment_tracker.storage.db import connect, create_database
from investment_tracker.storage.ledger import (DuplicateError, create_account,
                                               save_trade, to_cents, to_micro)
from tests.mock_cmc_pdfs.make_mock_receipts import write_all

BUY = Trade(
    side=TxnType.BUY, broker="Test broker", broker_ref="T-1",
    trade_date=date(2026, 1, 5), settlement_date=date(2026, 1, 7),
    ticker="XYZ", market="US", instrument_name="EXAMPLE CORP",
    quantity=Decimal("25"), price=Decimal("42.1375"), price_currency="USD",
    fx_rate=Decimal("1.523410"), brokerage=Decimal("11.00"),
    other_fees=Decimal("0.02"), gst=Decimal("1.00"),
    cash_aud=Decimal("-1615.84"))
SELL = replace(BUY, side=TxnType.SELL, broker_ref="T-2",
               quantity=Decimal("10"), cash_aud=Decimal("900.00"))


def temp_ledger(test):
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    path = Path(folder.name) / "ledger.db"
    key = secrets.token_hex(32)
    create_database(path, key)
    con = connect(path, key)
    test.addCleanup(con.close)
    return con


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.con = temp_ledger(self)
        self.account = create_account(self.con, "Test broker", "Main")

    def count(self, table):
        return self.con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def test_buy_saves_txn_and_parcel(self):
        txn_id = save_trade(self.con, self.account, BUY)
        row = self.con.execute(
            "SELECT type, trade_date, settlement_date, quantity_micro, "
            "price_micro, price_currency, fx_rate_micro, brokerage_cents, "
            "other_fees_cents, gst_cents, cash_aud_cents, broker_ref "
            "FROM txn WHERE id = ?", (txn_id,)).fetchone()
        self.assertEqual(row, ("BUY", "2026-01-05", "2026-01-07", 25_000_000,
                               42_137_500, "USD", 1_523_410, 1100, 2, 100,
                               -161584, "T-1"))
        self.assertEqual(self.con.execute(
            "SELECT source_txn_id, acquired_date, quantity_micro, "
            "cost_base_cents FROM parcel").fetchall(),
            [(txn_id, "2026-01-05", 25_000_000, 161584)])

    def test_sell_saves_txn_only(self):
        save_trade(self.con, self.account, BUY)
        txn_id = save_trade(self.con, self.account, SELL)
        self.assertEqual(self.con.execute(
            "SELECT type, cash_aud_cents FROM txn WHERE id = ?",
            (txn_id,)).fetchone(), ("SELL", 90000))
        self.assertEqual(self.count("parcel"), 1)

    def test_instrument_reused(self):
        save_trade(self.con, self.account, BUY)
        save_trade(self.con, self.account, SELL)
        self.assertEqual(self.count("instrument"), 1)

    def test_duplicate_confirmation(self):
        save_trade(self.con, self.account, BUY)
        with self.assertRaises(DuplicateError):
            save_trade(self.con, self.account, BUY)
        self.assertEqual((self.count("txn"), self.count("parcel")), (1, 1))

    def test_duplicate_file(self):
        sha = "a" * 64
        save_trade(self.con, self.account, BUY, file_sha256=sha, parser="test")
        with self.assertRaises(DuplicateError):
            save_trade(self.con, self.account, SELL, file_sha256=sha,
                       parser="test")
        self.assertEqual((self.count("txn"), self.count("import_file")), (1, 1))

    def test_refusals_save_nothing(self):
        cases = [(ValueError, replace(BUY, brokerage=Decimal("11.001"))),
                 (ValueError, replace(BUY, quantity=Decimal("0.0000001"))),
                 (ValueError, replace(BUY, broker="Other broker"))]
        for error, trade in cases:
            with self.subTest(trade), self.assertRaises(error):
                save_trade(self.con, self.account, trade)
        self.assertEqual((self.count("txn"), self.count("parcel"),
                          self.count("instrument")), (0, 0, 0))

    def test_currency_change_refused_and_rolled_back(self):
        save_trade(self.con, self.account, BUY)
        # The file row is written before the currency check fails,
        # so this shows a half-done save is undone
        with self.assertRaises(ValueError):
            save_trade(self.con, self.account,
                       replace(SELL, price_currency="EUR"),
                       file_sha256="b" * 64, parser="test")
        self.assertEqual((self.count("txn"), self.count("import_file")), (1, 0))

    def test_txn_type_matches_table(self):
        codes = {c for (c,) in self.con.execute("SELECT code FROM txn_type")}
        self.assertEqual(codes, {t.value for t in TxnType})


class ConversionTests(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(to_cents(Decimal("1.5")), 150)
        self.assertEqual(to_cents(Decimal("-1615.84")), -161584)
        self.assertEqual(to_micro(Decimal("1.523410")), 1_523_410)

    def test_refused(self):
        for convert, value in ((to_cents, Decimal("0.001")),
                               (to_micro, Decimal("1.0000001"))):
            with self.subTest(value), self.assertRaises(ValueError):
                convert(value)
        with self.assertRaises(TypeError):
            to_cents(1.5)


class TradeTests(unittest.TestCase):
    def test_bad_trades(self):
        cases = [(TypeError, {"quantity": 25.0}),
                 (ValueError, {"side": TxnType.DIVIDEND}),
                 (ValueError, {"cash_aud": Decimal("1615.84")}),
                 (ValueError, {"brokerage": Decimal("-1")}),
                 (ValueError, {"settlement_date": date(2026, 1, 1)})]
        for error, change in cases:
            with self.subTest(change), self.assertRaises(error):
                replace(BUY, **change)


class CmcEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        write_all(cls.folder)

    def test_fee_mapping(self):
        trade = parse_trade(self.folder / "05_sell_with_exch_fee.pdf")
        self.assertEqual(
            (trade.side, trade.broker_ref, trade.price, trade.fx_rate,
             trade.other_fees, trade.cash_aud),
            (TxnType.SELL, "99990005", Decimal("143.0040"),
             Decimal("1.388784"), Decimal("0.02"), Decimal("992.99")))

    def test_application_money_refused(self):
        result = parse_pdf(self.folder / "01_buy_single_share_no_fees.pdf")
        with self.assertRaises(ParseError):
            to_trade(dict(result, application_money=Decimal("5.00")))

    def test_parse_and_save(self):
        con = temp_ledger(self)
        account = create_account(con, "CMC Markets", "Test account")
        for name in ("02_buy_multi_share_brokerage.pdf",
                     "05_sell_with_exch_fee.pdf"):
            path = self.folder / name
            save_trade(con, account, parse_trade(path),
                       file_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                       parser="cmc_pdf v1")
        self.assertEqual(con.execute(
            "SELECT type, cash_aud_cents, import_file_id IS NOT NULL FROM txn "
            "ORDER BY id").fetchall(),
            [("BUY", -161582, 1), ("SELL", 99299, 1)])
        self.assertEqual(con.execute(
            "SELECT quantity_micro, cost_base_cents FROM parcel").fetchall(),
            [(25_000_000, 161582)])


if __name__ == "__main__":
    unittest.main()
