"""Standard records shared by every broker parser and the ledger.

A parser turns its broker's layout into these; nothing else knows the layout.
"""
from dataclasses import dataclass, fields
from datetime import date
from decimal import Decimal
from enum import StrEnum


class TxnType(StrEnum):
    """Mirrors the txn_type table in db/schema.sql."""
    BUY = "BUY"
    SELL = "SELL"
    DIVIDEND = "DIVIDEND"
    DRP = "DRP"
    SPLIT = "SPLIT"
    TRANSFER_IN = "TRANSFER_IN"
    TRANSFER_OUT = "TRANSFER_OUT"
    DEPOSIT = "DEPOSIT"
    WITHDRAWAL = "WITHDRAWAL"
    FEE = "FEE"


@dataclass(frozen=True)
class Trade:
    """One buy or sell, as every parser must report it. Amounts are Decimal."""
    side: TxnType
    broker: str             # platform name, e.g. "CMC Markets"
    broker_ref: str         # confirmation number
    trade_date: date
    settlement_date: date
    ticker: str
    market: str             # US, ASX ...
    instrument_name: str
    quantity: Decimal
    price: Decimal          # per unit, in price_currency
    price_currency: str
    fx_rate: Decimal        # AUD per 1 unit of price_currency
    brokerage: Decimal      # AUD, as printed
    other_fees: Decimal     # AUD, as printed
    gst: Decimal            # AUD, as printed; may already be inside the fees
    cash_aud: Decimal       # signed: money out < 0, money in > 0

    def __post_init__(self):
        object.__setattr__(self, "side", TxnType(self.side))
        if self.side not in (TxnType.BUY, TxnType.SELL):
            raise ValueError("a trade must be a BUY or a SELL")
        for f in fields(self):
            if f.type is Decimal and not isinstance(getattr(self, f.name), Decimal):
                raise TypeError(f"{f.name} must be a Decimal")
            if f.type is date and not isinstance(getattr(self, f.name), date):
                raise TypeError(f"{f.name} must be a date")
        if min(self.quantity, self.price, self.fx_rate) <= 0:
            raise ValueError("quantity, price and rate must be above zero")
        if min(self.brokerage, self.other_fees, self.gst) < 0:
            raise ValueError("fees and GST can't be negative")
        if (self.cash_aud < 0) != (self.side is TxnType.BUY) or self.cash_aud == 0:
            raise ValueError("cash direction doesn't match buy or sell")
        if self.settlement_date < self.trade_date:
            raise ValueError("settlement is before the trade date")
