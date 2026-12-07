"""Checks that the ledger file is encrypted and needs its key.

Uses throwaway keys and fake data in a temporary folder.
"""
import secrets
import sqlite3
import tempfile
import unittest
from pathlib import Path

from sqlcipher3 import dbapi2 as sqlcipher

from investment_tracker.storage.db import connect

MARKER = "FAKE-MARKER-NOT-REAL-DATA"


class EncryptionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test-ledger"
        self.key = secrets.token_hex(32)
        con = connect(self.path, self.key)
        with con:
            con.execute("CREATE TABLE note (body TEXT)")
            con.execute("INSERT INTO note VALUES (?)", (MARKER,))
        con.close()

    def test_right_key_reads_data(self):
        con = connect(self.path, self.key)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("SELECT body FROM note").fetchall(),
                         [(MARKER,)])

    def test_wrong_key_fails(self):
        with self.assertRaises(sqlcipher.DatabaseError):
            connect(self.path, secrets.token_hex(32))

    def test_no_key_fails(self):
        for library in (sqlcipher, sqlite3):
            with self.subTest(library.__name__):
                con = library.connect(str(self.path))
                self.addCleanup(con.close)
                with self.assertRaises(library.DatabaseError):
                    con.execute("SELECT body FROM note")

    def test_file_is_not_plain_text(self):
        # Fails if the library silently ignored the key
        raw = self.path.read_bytes()
        self.assertFalse(raw.startswith(b"SQLite format 3"))
        self.assertNotIn(MARKER.encode(), raw)

    def test_short_key_rejected(self):
        with self.assertRaises(ValueError):
            connect(self.path, "ab" * 16)


if __name__ == "__main__":
    unittest.main()
