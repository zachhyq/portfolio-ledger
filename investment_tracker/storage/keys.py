"""The ledger key, kept in macOS Keychain."""
import secrets

import keyring

SERVICE = "investment-tracker"
ACCOUNT = "ledger-key"


def get_key():
    return keyring.get_password(SERVICE, ACCOUNT)


def create_key():
    """Make and store a new key. Never replaces an existing one."""
    if get_key() is not None:
        raise RuntimeError("a ledger key already exists in Keychain")
    key = secrets.token_hex(32)
    keyring.set_password(SERVICE, ACCOUNT, key)
    return key