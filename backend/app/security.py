"""Хеширование паролей (scrypt) и токены доступа (JWT)."""
import base64
import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta

import jwt

from .config import get_settings

_N, _R, _P = 2 ** 14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return 'scrypt$' + base64.b64encode(salt).decode() + '$' + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_b64, digest_b64 = stored.split('$')
    except ValueError:
        return False
    salt, digest = base64.b64decode(salt_b64), base64.b64decode(digest_b64)
    probe = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return hmac.compare_digest(probe, digest)


def create_token(user_id: int, role: str) -> str:
    s = get_settings()
    payload = {'sub': str(user_id), 'role': role, 'exp': datetime.now(UTC) + timedelta(hours=s.jwt_ttl_hours)}
    return jwt.encode(payload, s.jwt_secret, algorithm='HS256')


def decode_token(token: str) -> dict:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=['HS256'])
