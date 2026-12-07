"""Checks that db/schema.sql loads and its constraints hold (plain SQLite)."""
import sqlite3
import unittest
from pathlib import Path

SCHEMA = (Path(__file__).parent.parent / "db" / "schema.sql").read_text()


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(SCHEMA)
        self.db.execute("INSERT INTO platform VALUES (1, 'Test broker')")
        self.db.execute("INSERT INTO account (id, platform_id, nickname) VALUES (1, 1, 'Main')")

    def deposit(self, **values):
        row = {"account_id": 1, "type": "DEPOSIT", "trade_date": "2026-01-05",
               "cash_aud_cents": 100, **values}
        cols = ", ".join(row)
        marks = ", ".join("?" * len(row))
        self.db.execute(f"INSERT INTO txn ({cols}) VALUES ({marks})", list(row.values()))

    def test_valid_deposit(self):
        self.deposit()

    def test_rejects_bad_rows(self):
        bad = [{"type": "GIFT"}, {"trade_date": "05/01/2026"},
               {"trade_date": "2026-02-30"}, {"cash_aud_cents": 1.5}]
        for values in bad:
            with self.subTest(values), self.assertRaises(sqlite3.DatabaseError):
                self.deposit(**values)

    def test_duplicate_confirmation(self):
        self.deposit(broker_ref="111")
        with self.assertRaises(sqlite3.IntegrityError):
            self.deposit(broker_ref="111")


if __name__ == "__main__":
    unittest.main()
