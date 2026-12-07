"""Open the encrypted ledger. The only module that talks to SQLCipher."""
from sqlcipher3 import dbapi2 as sqlcipher


def connect(path, key_hex):
    """Open (or create) an encrypted database with a 32-byte hex key."""
    if len(bytes.fromhex(key_hex)) != 32:
        raise ValueError("key must be 64 hex characters")
    con = sqlcipher.connect(str(path))
    con.execute(f"PRAGMA key = \"x'{key_hex}'\"")  # must come first
    con.execute("PRAGMA foreign_keys = ON")
    # A wrong key only fails once the file is read, so read it now
    con.execute("SELECT count(*) FROM sqlite_master")
    return con
