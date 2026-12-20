"""Auth utilities: password hashing, JWT, API key hashing (production)."""
from datetime import datetime, timezone, timedelta
from typing import Any
from uuid import uuid4

import hashlib
import bcrypt
from jose import JWTError, jwt

from .config import settings


def hash_password(plain: str) -> str:
    # bcrypt has a 72-byte limit; truncate to avoid ValueError in strict bcrypt builds
    raw = plain.encode("utf-8")
    if len(raw) > 72:
        raw = raw[:72]
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=settings.bcrypt_rounds)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    raw = plain.encode("utf-8")
    if len(raw) > 72:
        raw = raw[:72]
    return bcrypt.checkpw(raw, hashed.encode("utf-8"))


def create_access_token(
    sub: str,
    role: str,
    expires_delta: timedelta | None = None,
    *,
    issued_after_ms: int | None = None,
) -> str:
    """Mint an access token.

    ``issued_after_ms`` guarantees the token's ``iat_ms`` is strictly later than a
    per-user revocation cutoff just written, so the session that changed the
    password can be handed a token the cutoff does not reject.
    """
    now = datetime.now(timezone.utc)
    iat_ms = int(now.timestamp() * 1000)
    if issued_after_ms is not None and iat_ms <= issued_after_ms:
        iat_ms = issued_after_ms + 1
    to_encode: dict[str, Any] = {
        "sub": sub,
        "role": role,
        "jti": str(uuid4()),
        # Millisecond issue time. ``iat`` is whole seconds, which cannot tell a
        # token minted just before a password change from one minted just after
        # it in the same second; per-user revocation compares against this.
        "iat_ms": iat_ms,
    }
    expire = now + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode["exp"] = expire
    to_encode["iat"] = now
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        return payload
    except JWTError:
        return None


def hash_api_key(plain_key: str) -> str:
    """Constant-time hash for API key lookup. Store this, never the plain key."""
    return hashlib.sha256(plain_key.encode()).hexdigest()


def verify_api_key_prefix(header_value: str) -> bool:
    """Check that key starts with configured prefix (e.g. ahub_)."""
    return header_value.strip().lower().startswith(settings.api_key_prefix.lower())
