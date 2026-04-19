from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from config.settings import settings

SALT_BYTES = 16


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    derived = hashlib.scrypt(password.encode('utf-8'), salt=salt, n=2**14, r=8, p=1)
    return 'scrypt$%s$%s' % (
        base64.b64encode(salt).decode('ascii'),
        base64.b64encode(derived).decode('ascii'),
    )


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        scheme, encoded_salt, encoded_value = encoded_hash.split('$', 2)
    except ValueError:
        return False
    if scheme != 'scrypt':
        return False
    salt = base64.b64decode(encoded_salt.encode('ascii'))
    expected = base64.b64decode(encoded_value.encode('ascii'))
    current = hashlib.scrypt(password.encode('utf-8'), salt=salt, n=2**14, r=8, p=1)
    return hmac.compare_digest(current, expected)


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def compute_session_expiry() -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=settings.session_minutes)).isoformat()
