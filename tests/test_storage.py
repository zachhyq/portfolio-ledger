"""Checks that the ledger file is encrypted and needs its key.

Uses throwaway keys and fake data in a temporary folder.
"""
import os
import secrets
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sqlcipher3 import dbapi2 as sqlcipher

from investment_tracker.storage import keys
from investment_tracker.storage.db import REPO, connect, create_database, db_path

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


class CreateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "ledger.db"
        self.key = secrets.token_hex(32)

    def test_creates_schema(self):
        create_database(self.path, self.key)
        con = connect(self.path, self.key)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("SELECT version FROM schema_version").fetchall(),
                         [(1,)])
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_refuses_existing_file(self):
        create_database(self.path, self.key)
        with self.assertRaises(FileExistsError):
            create_database(self.path, self.key)

    def test_refuses_missing_folder(self):
        with self.assertRaises(FileNotFoundError):
            create_database(self.path.parent / "missing" / "ledger.db", self.key)


class PathTests(unittest.TestCase):
    def path_with(self, value):
        with mock.patch.dict(os.environ):
            os.environ.pop("INVESTMENT_DB_PATH", None)
            if value is not None:
                os.environ["INVESTMENT_DB_PATH"] = value
            return db_path()

    def test_default(self):
        self.assertEqual(self.path_with(None),
                         (Path.home() / "InvestmentData" / "ledger.db").resolve())

    def test_tilde_expanded(self):
        self.assertEqual(self.path_with("~/Desktop/Test/ledger.db"),
                         (Path.home() / "Desktop" / "Test" / "ledger.db").resolve())

    def test_rejects_bad_paths(self):
        for bad in ("ledger.db", str(REPO / "ledger.db"),
                    "~/Library/Mobile Documents/x/ledger.db"):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.path_with(bad)


class KeyTests(unittest.TestCase):
    def test_never_overwrites(self):
        store = {}  # stands in for Keychain; the real one is never touched
        with mock.patch.object(keys.keyring, "get_password",
                               lambda s, a: store.get((s, a))), \
             mock.patch.object(keys.keyring, "set_password",
                               lambda s, a, v: store.__setitem__((s, a), v)):
            key = keys.create_key()
            self.assertEqual(len(bytes.fromhex(key)), 32)
            with self.assertRaises(RuntimeError):
                keys.create_key()
            self.assertEqual(keys.get_key(), key)


if __name__ == "__main__":
    unittest.main()
