"""Create the encrypted ledger once.

Run: uv run --env-file .env python -m investment_tracker.storage.init
"""
import sys

from .db import connect, create_database, db_path
from .keys import create_key, get_key

KNOWN = (ValueError, FileExistsError, FileNotFoundError, RuntimeError)


def main():
    try:
        path = db_path()
        if path.exists():
            print("A database already exists there. Nothing changed.", file=sys.stderr)
            return 1
        if get_key() is not None:
            print("A key is already in Keychain but there is no database at this "
                  "path. Check INVESTMENT_DB_PATH. Nothing changed.", file=sys.stderr)
            return 1
        key = create_key()
        create_database(path, key)
        connect(path, key).close()  # reopen to prove the key works
    except KNOWN as error:
        print(f"Init failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"Init failed ({type(error).__name__})", file=sys.stderr)
        return 1
    print(f"Created {path}")
    print("Next: back up the key to your password manager (see README).")
    return 0


if __name__ == "__main__":
    sys.exit(main())