"""Open and create the encrypted ledger. The only module that talks to SQLCipher."""
import os
from pathlib import Path

from sqlcipher3 import dbapi2 as sqlcipher

REPO = Path(__file__).resolve().parents[2]
SCHEMA = REPO / "db" / "schema.sql"
DEFAULT_PATH = "~/InvestmentData/ledger.db"
ICLOUD = Path.home() / "Library" / "Mobile Documents"


def connect(path, key_hex):
    """Open (or create) an encrypted database with a 32-byte hex key."""
    if len(bytes.fromhex(key_hex)) != 32:
        raise ValueError("key must be 64 hex characters")
    con = sqlcipher.connect(str(path))
    try:
        con.execute(f"PRAGMA key = \"x'{key_hex}'\"")  # must come first
        con.execute("PRAGMA foreign_keys = ON")
        # A wrong key only fails once the file is read, so read it now
        con.execute("SELECT count(*) FROM sqlite_master")
    except Exception:
        con.close()
        raise
    return con


def db_path():
    """The ledger path: INVESTMENT_DB_PATH if set, else the default."""
    path = Path(os.environ.get("INVESTMENT_DB_PATH", DEFAULT_PATH)).expanduser()
    if not path.is_absolute():
        raise ValueError("INVESTMENT_DB_PATH must be an absolute path")
    path = path.resolve()
    if path.is_relative_to(REPO):
        raise ValueError("the database must be outside the repo")
    if path.is_relative_to(ICLOUD.resolve()):
        raise ValueError("the database must not be in iCloud Drive")
    return path


def create_database(path, key_hex):
    """Create a new ledger from db/schema.sql. Never overwrites."""
    path = Path(path)
    if path.exists():
        raise FileExistsError("a database already exists at that path")
    if not path.parent.is_dir():
        raise FileNotFoundError("the database folder does not exist")
    con = connect(path, key_hex)
    try:
        with con:
            con.executescript(SCHEMA.read_text())
        if con.execute("SELECT version FROM schema_version").fetchall() != [(1,)]:
            raise RuntimeError("schema version check failed")
    except Exception:
        con.close()
        path.unlink(missing_ok=True)  # don't leave a half-made file
        raise
    con.close()
    path.chmod(0o600)  # only your user can read it