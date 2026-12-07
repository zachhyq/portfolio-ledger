"""Write trades to the ledger.

Amounts become integers here: cents for money, millionths for quantities, prices
and rates. A value that doesn't fit exactly is refused, never rounded.
Error messages name the check that failed, never the values.
"""
from datetime import datetime, timezone
from decimal import Decimal

from investment_tracker.models import Trade, TxnType


class DuplicateError(Exception):
    """The trade or file is already in the ledger."""


def _exact(value, places, field):
    if not isinstance(value, Decimal):
        raise TypeError(f"{field} must be a Decimal")
    scaled = value.scaleb(places)
    if scaled != scaled.to_integral_value():
        raise ValueError(f"{field} has more than {places} decimal places")
    return int(scaled)


def to_cents(value, field="amount"):
    return _exact(value, 2, field)


def to_micro(value, field="value"):
    return _exact(value, 6, field)


def _platform_id(con, name):
    con.execute("INSERT OR IGNORE INTO platform (name) VALUES (?)", (name,))
    return con.execute("SELECT id FROM platform WHERE name = ?",
                       (name,)).fetchone()[0]


def platform_id(con, name):
    """The platform's id, adding it if new."""
    with con:
        return _platform_id(con, name)


def create_account(con, platform, nickname):
    """Add an account. Use a nickname, never the account number."""
    with con:
        cur = con.execute(
            "INSERT INTO account (platform_id, nickname) VALUES (?, ?)",
            (_platform_id(con, platform), nickname))
    return cur.lastrowid


def _instrument_id(con, trade):
    row = con.execute(
        "SELECT id, currency FROM instrument WHERE ticker = ? AND market = ?",
        (trade.ticker, trade.market)).fetchone()
    if row is None:
        return con.execute(
            "INSERT INTO instrument (ticker, market, name, currency) "
            "VALUES (?, ?, ?, ?)",
            (trade.ticker, trade.market, trade.instrument_name,
             trade.price_currency)).lastrowid
    if row[1] != trade.price_currency:
        raise ValueError("price currency differs from the stored instrument")
    return row[0]


def save_trade(con, account_id, trade, *, file_sha256=None, parser=None):
    """Save a trade, and for a buy its parcel, in one transaction.

    file_sha256 and parser record which file the trade came from; give both or
    neither. Returns the new txn id. Nothing is saved if any step fails.
    """
    if not isinstance(trade, Trade):
        raise TypeError("trade must be a Trade")
    if (file_sha256 is None) != (parser is None):
        raise ValueError("give both file_sha256 and parser, or neither")

    # Convert everything before writing anything
    quantity = to_micro(trade.quantity, "quantity")
    price = to_micro(trade.price, "price")
    fx_rate = to_micro(trade.fx_rate, "fx_rate")
    brokerage = to_cents(trade.brokerage, "brokerage")
    other_fees = to_cents(trade.other_fees, "other_fees")
    gst = to_cents(trade.gst, "gst")
    cash = to_cents(trade.cash_aud, "cash_aud")

    with con:
        account = con.execute(
            "SELECT p.name FROM account a JOIN platform p ON p.id = a.platform_id "
            "WHERE a.id = ?", (account_id,)).fetchone()
        if account is None:
            raise ValueError("account not found")
        if account[0] != trade.broker:
            raise ValueError("trade is from a different broker than the account")
        if con.execute("SELECT 1 FROM txn WHERE account_id = ? AND broker_ref = ?",
                       (account_id, trade.broker_ref)).fetchone():
            raise DuplicateError(
                "this confirmation number is already saved for this account")

        file_id = None
        if file_sha256 is not None:
            if con.execute("SELECT 1 FROM import_file WHERE sha256 = ?",
                           (file_sha256,)).fetchone():
                raise DuplicateError("this file has already been imported")
            file_id = con.execute(
                "INSERT INTO import_file (sha256, parser, imported_at) "
                "VALUES (?, ?, ?)",
                (file_sha256, parser,
                 datetime.now(timezone.utc).isoformat(timespec="seconds"))
            ).lastrowid

        instrument = _instrument_id(con, trade)
        txn_id = con.execute(
            "INSERT INTO txn (account_id, instrument_id, type, trade_date, "
            "settlement_date, quantity_micro, price_micro, price_currency, "
            "fx_rate_micro, brokerage_cents, other_fees_cents, gst_cents, "
            "cash_aud_cents, broker_ref, import_file_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (account_id, instrument, trade.side.value,
             trade.trade_date.isoformat(), trade.settlement_date.isoformat(),
             quantity, price, trade.price_currency, fx_rate, brokerage,
             other_fees, gst, cash, trade.broker_ref, file_id)).lastrowid

        if trade.side is TxnType.BUY:
            # Cost base: everything paid, fees and GST included.
            # Acquired on the trade (contract) date, as CGT uses.
            con.execute(
                "INSERT INTO parcel (account_id, instrument_id, source_txn_id, "
                "acquired_date, quantity_micro, cost_base_cents) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (account_id, instrument, txn_id, trade.trade_date.isoformat(),
                 quantity, -cash))
    return txn_id
