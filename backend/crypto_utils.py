"""Symmetric encryption for secrets an org stores on its own row
(Telegram bot token, Gemini API key) so they are never kept in plaintext
in the database. Key is derived from SECRET_KEY so no extra env var is
required — rotating SECRET_KEY invalidates stored integration secrets,
same as it invalidates login sessions.
"""
import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken

_SECRET_KEY = os.getenv("SECRET_KEY") or "insecure-dev-key-set-SECRET_KEY-env-var"
_FERNET_KEY = base64.urlsafe_b64encode(hashlib.sha256(_SECRET_KEY.encode("utf-8")).digest())
_fernet = Fernet(_FERNET_KEY)


def encrypt_secret(plain: str) -> str:
    if not plain:
        return ""
    return _fernet.encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet.decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return ""


def mask_secret(plain: str, keep: int = 4) -> str:
    if not plain:
        return ""
    if len(plain) <= keep:
        return "*" * len(plain)
    return f"{'*' * (len(plain) - keep)}{plain[-keep:]}"


# --- Recoverable org-admin credentials (master-admin vault) ---------------
# Org admin passwords are bcrypt/pbkdf2-hashed for login AND kept as a
# Fernet-encrypted copy so the platform master admin can look them up.
# Set CREDENTIAL_ENCRYPTION_KEY (any long random string) in Railway Variables
# so this key is independent of SECRET_KEY; falls back to SECRET_KEY.
# WARNING: changing/losing this key makes all stored copies unreadable.
_CRED_KEY_SRC = os.getenv("CREDENTIAL_ENCRYPTION_KEY") or _SECRET_KEY
_cred_fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(("cred:" + _CRED_KEY_SRC).encode("utf-8")).digest()))


def encrypt_credential(plain: str) -> str:
    return _cred_fernet.encrypt(plain.encode("utf-8")).decode("ascii") if plain else ""


def decrypt_credential(token: str):
    if not token:
        return None
    try:
        return _cred_fernet.decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None
