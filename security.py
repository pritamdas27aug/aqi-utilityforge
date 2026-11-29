"""Password hashing, profile encryption, and session-token helpers."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from functools import lru_cache
from typing import Any, cast

from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv


@lru_cache(maxsize=8)
def _fernet_for_key(value: str) -> Fernet:
    try:
        return Fernet(value.encode("utf-8"))
    except (ValueError, TypeError) as error:
        raise RuntimeError("The APP_ENCRYPTION_KEY in .env is invalid. Restore the original key.") from error


def _load_encryption_key() -> Fernet:
    load_dotenv()
    value = os.getenv("APP_ENCRYPTION_KEY", "").strip()
    if not value:
        raise RuntimeError("The local encryption key is missing. Run: python setup_env.py")
    return _fernet_for_key(value)


def encrypt_profile_details(details: dict[str, Any]) -> str:
    data = json.dumps(details, ensure_ascii=False).encode("utf-8")
    return _load_encryption_key().encrypt(data).decode("utf-8")


def decrypt_profile_details(encrypted_text: str) -> dict[str, Any]:
    try:
        data = _load_encryption_key().decrypt(encrypted_text.encode("utf-8"))
        return cast(dict[str, Any], json.loads(data.decode("utf-8")))
    except InvalidToken as error:
        raise RuntimeError(
            "This profile cannot be opened. Restore the original APP_ENCRYPTION_KEY from your backup."
        ) from error


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    chosen_salt = salt or os.urandom(16)
    result = hashlib.scrypt(password.encode("utf-8"), salt=chosen_salt, n=2**14, r=8, p=1, dklen=64)
    return chosen_salt.hex(), result.hex()


def password_matches(password: str, saved_salt: str, saved_hash: str) -> bool:
    try:
        _, candidate = hash_password(password, bytes.fromhex(saved_salt))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, saved_hash)


def create_session_token() -> str:
    return secrets.token_urlsafe(48)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_reset_token() -> str:
    return secrets.token_urlsafe(40)


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
