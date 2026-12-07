-- Investment ledger schema, version 1. SQLite / SQLCipher.
-- Money: integer cents. Quantities, prices, FX rates: integer millionths.
PRAGMA foreign_keys = ON;

CREATE TABLE schema_version (version INTEGER NOT NULL) STRICT;
INSERT INTO schema_version VALUES (1);

CREATE TABLE platform (            -- CMC Markets, a future broker
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
) STRICT;

CREATE TABLE account (             -- an account held on a platform
    id            INTEGER PRIMARY KEY,
    platform_id   INTEGER NOT NULL REFERENCES platform(id),
    nickname      TEXT NOT NULL UNIQUE,     -- not the account number
    owner_type    TEXT NOT NULL DEFAULT 'individual',
    base_currency TEXT NOT NULL DEFAULT 'AUD'
) STRICT;

CREATE TABLE instrument (          -- a security, not just a ticker
    id         INTEGER PRIMARY KEY,
    ticker     TEXT NOT NULL,
    market     TEXT NOT NULL,       -- US, ASX ...
    name       TEXT,
    currency   TEXT NOT NULL,
    asset_type TEXT NOT NULL DEFAULT 'share',  -- share, etf, fund, crypto
    UNIQUE (ticker, market)
) STRICT;

CREATE TABLE txn_type (            -- lookup table: add rows, not columns
    code        TEXT PRIMARY KEY,
    description TEXT NOT NULL
) STRICT;
INSERT INTO txn_type VALUES
    ('BUY','Purchase'), ('SELL','Sale'), ('DIVIDEND','Cash dividend'),
    ('DRP','Dividend reinvestment'), ('SPLIT','Share split or consolidation'),
    ('TRANSFER_IN','Shares moved in'), ('TRANSFER_OUT','Shares moved out'),
    ('DEPOSIT','Cash in'), ('WITHDRAWAL','Cash out'), ('FEE','Standalone fee');

CREATE TABLE import_file (         -- where a row came from
    id          INTEGER PRIMARY KEY,
    sha256      TEXT NOT NULL UNIQUE,
    parser      TEXT NOT NULL,      -- e.g. cmc_pdf v2
    imported_at TEXT NOT NULL
) STRICT;

CREATE TABLE txn (                 -- "transaction" is an SQL keyword
    id               INTEGER PRIMARY KEY,
    account_id       INTEGER NOT NULL REFERENCES account(id),
    instrument_id    INTEGER REFERENCES instrument(id),  -- NULL for cash-only
    type             TEXT NOT NULL REFERENCES txn_type(code),
    trade_date       TEXT NOT NULL CHECK (trade_date IS date(trade_date)),
    settlement_date  TEXT CHECK (settlement_date IS NULL OR settlement_date IS date(settlement_date)),
    quantity_micro   INTEGER CHECK (quantity_micro > 0),
    price_micro      INTEGER CHECK (price_micro >= 0),   -- in price_currency
    price_currency   TEXT,
    fx_rate_micro    INTEGER CHECK (fx_rate_micro > 0),  -- AUD per 1 unit
    brokerage_cents  INTEGER NOT NULL DEFAULT 0,
    other_fees_cents INTEGER NOT NULL DEFAULT 0,
    gst_cents        INTEGER NOT NULL DEFAULT 0,
    cash_aud_cents   INTEGER NOT NULL,  -- signed: money out < 0, in > 0
    broker_ref       TEXT,              -- confirmation number
    import_file_id   INTEGER REFERENCES import_file(id),
    notes            TEXT,
    UNIQUE (account_id, broker_ref),
    CHECK (type NOT IN ('BUY','SELL')
           OR (instrument_id IS NOT NULL AND quantity_micro IS NOT NULL
               AND price_micro IS NOT NULL))
) STRICT;
CREATE INDEX txn_by_instrument ON txn (instrument_id, trade_date);

CREATE TABLE parcel (              -- shares acquired together, for CGT
    id             INTEGER PRIMARY KEY,
    account_id     INTEGER NOT NULL REFERENCES account(id),
    instrument_id  INTEGER NOT NULL REFERENCES instrument(id),
    source_txn_id  INTEGER NOT NULL REFERENCES txn(id),  -- BUY, DRP, TRANSFER_IN
    acquired_date  TEXT NOT NULL CHECK (acquired_date IS date(acquired_date)),
    quantity_micro INTEGER NOT NULL CHECK (quantity_micro > 0),
    cost_base_cents INTEGER NOT NULL
) STRICT;

CREATE TABLE parcel_match (        -- which parcels a sale used
    id             INTEGER PRIMARY KEY,
    sell_txn_id    INTEGER NOT NULL REFERENCES txn(id),
    parcel_id      INTEGER NOT NULL REFERENCES parcel(id),
    quantity_micro INTEGER NOT NULL CHECK (quantity_micro > 0),
    UNIQUE (sell_txn_id, parcel_id)
) STRICT;
