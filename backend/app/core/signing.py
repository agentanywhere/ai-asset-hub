"""Hub Ed25519 signing identity for custody attestations.

Signing profile
==============

* Algorithm: Ed25519.
* Env (optional, production)::

    HUB_SIGNING_KEY_B64URL   PKCS#8 private key, base64url
    HUB_PUBLIC_KEY_B64URL    SPKI public key, base64url
    HUB_SIGNING_KID          short stable id → published as ``hub-<name>``
    HUB_SIGNING_KEY_PATH     file to persist a generated key

* Key ids: ``hub-<name>`` when configured via ``HUB_SIGNING_KID``;
  ``hub-dev-<fingerprint>`` when a key is generated and persisted locally.
  Verifiers can tell the states apart without asking.

* Unsubstituted placeholders of the form ``$(HUB_SIGNING_KEY_B64URL)`` and
  empty or whitespace values count as unset.

* Corrupt env material logs a warning and falls through to the persisted /
  generated path rather than crashing the process.

The compliance-pack Ed25519 key remains separate (see ``compliance_pack.py``).
This module never uses ``SECRET_KEY`` or HMAC.
"""

from __future__ import annotations

import base64
import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from app.core.config import get_settings
from app.core.env_placeholders import read_env_value

log = logging.getLogger(__name__)

ALGORITHM = "ed25519"
HUB_KEYS_SPEC = "hub-keys/1"


class SigningError(Exception):
    """Base class for hub signing failures with an actionable message."""


class SigningConfigurationError(SigningError):
    """Signing keys or keystore path are misconfigured."""


@dataclass(frozen=True)
class HubKeySet:
    kid: str
    private_key: Ed25519PrivateKey
    public_key: Ed25519PublicKey
    public_key_b64url: str
    public_key_pem: str
    from_env: bool


_CACHED: HubKeySet | None = None


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    padded = text + "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def fingerprint_kid(public_key_b64url: str) -> str:
    """First 12 hex chars of sha256(publicKeyB64Url) — human-readable."""
    return hashlib.sha256(public_key_b64url.encode("ascii")).hexdigest()[:12]


def configured_kid(name: str | None, *, public_key_b64url: str) -> str:
    """Build a ``hub-<name>`` kid from env, or ``hub-<fingerprint>`` if name absent."""
    cleaned = read_env_value(name)
    if cleaned:
        if cleaned.startswith("hub-"):
            return cleaned
        return f"hub-{cleaned}"
    return f"hub-{fingerprint_kid(public_key_b64url)}"


def generated_kid(public_key_b64url: str) -> str:
    return f"hub-dev-{fingerprint_kid(public_key_b64url)}"


def _public_exports(public_key: Ed25519PublicKey) -> tuple[str, str]:
    der = public_key.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return _b64url_encode(der), pem


def _load_from_env() -> HubKeySet | None:
    settings = get_settings()
    sk = read_env_value(settings.hub_signing_key_b64url)
    pk = read_env_value(settings.hub_public_key_b64url)
    kid_env = read_env_value(settings.hub_signing_kid)
    if not sk or not pk:
        return None
    try:
        private_key = serialization.load_der_private_key(_b64url_decode(sk), password=None)
        public_key = serialization.load_der_public_key(_b64url_decode(pk))
        if not isinstance(private_key, Ed25519PrivateKey):
            raise SigningConfigurationError(
                "HUB_SIGNING_KEY_B64URL must be an Ed25519 PKCS#8 private key"
            )
        if not isinstance(public_key, Ed25519PublicKey):
            raise SigningConfigurationError(
                "HUB_PUBLIC_KEY_B64URL must be an Ed25519 SPKI public key"
            )
        public_key_b64url, public_key_pem = _public_exports(public_key)
        kid = configured_kid(kid_env, public_key_b64url=public_key_b64url)
        return HubKeySet(
            kid=kid,
            private_key=private_key,
            public_key=public_key,
            public_key_b64url=public_key_b64url,
            public_key_pem=public_key_pem,
            from_env=True,
        )
    except SigningConfigurationError:
        raise
    except Exception as exc:
        log.warning(
            "failed to parse HUB_SIGNING_* / HUB_PUBLIC_KEY_* env keys; "
            "falling back to persisted or generated key: %s",
            exc,
        )
        return None


def _keystore_path() -> Path:
    settings = get_settings()
    raw = read_env_value(settings.hub_signing_key_path) or ".aihub/hub_signing_ed25519.pem"
    return Path(raw).expanduser()


def _load_from_path(path: Path) -> Ed25519PrivateKey | None:
    if not path.is_file():
        return None
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    except Exception as exc:
        log.warning(
            "corrupt hub signing key at %s (%s); will regenerate if needed",
            path,
            exc,
        )
        return None
    if not isinstance(key, Ed25519PrivateKey):
        log.warning(
            "hub signing key at %s is not Ed25519; will regenerate if needed",
            path,
        )
        return None
    return key


def _persist_private_key(path: Path, key: Ed25519PrivateKey) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        pem = key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        path.write_bytes(pem)
        path.chmod(0o600)
    except OSError as exc:
        raise SigningConfigurationError(
            f"could not persist hub signing key to {path}: {exc}"
        ) from exc
    log.warning(
        "Hub signing: generated a NEW Ed25519 key at %s. "
        "BACK UP this file and keep it secret — losing it changes the custody "
        "attestation signing identity (verifiers would need a new public key). "
        "Prefer setting HUB_SIGNING_KEY_B64URL / HUB_PUBLIC_KEY_B64URL / "
        "HUB_SIGNING_KID in production.",
        path,
    )


def _keyset_from_private(private_key: Ed25519PrivateKey, *, from_env: bool, kid: str) -> HubKeySet:
    public_key = private_key.public_key()
    public_key_b64url, public_key_pem = _public_exports(public_key)
    return HubKeySet(
        kid=kid,
        private_key=private_key,
        public_key=public_key,
        public_key_b64url=public_key_b64url,
        public_key_pem=public_key_pem,
        from_env=from_env,
    )


def load_or_generate_hub_keys() -> HubKeySet:
    """Resolve the process signing identity (env → file → generate+persist)."""
    from_env = _load_from_env()
    if from_env is not None:
        return from_env

    path = _keystore_path()
    existing = _load_from_path(path)
    if existing is not None:
        public_b64, _ = _public_exports(existing.public_key())
        return _keyset_from_private(
            existing, from_env=False, kid=generated_kid(public_b64)
        )

    key = Ed25519PrivateKey.generate()
    _persist_private_key(path, key)
    public_b64, _ = _public_exports(key.public_key())
    return _keyset_from_private(key, from_env=False, kid=generated_kid(public_b64))


def get_hub_keys() -> HubKeySet:
    global _CACHED
    if _CACHED is None:
        _CACHED = load_or_generate_hub_keys()
    return _CACHED


def reset_hub_keys_for_tests() -> None:
    """Drop the process cache (unit tests only)."""
    global _CACHED
    _CACHED = None


def sign_message(message: bytes) -> tuple[str, str]:
    """Return ``(signature_b64, kid)`` for arbitrary bytes."""
    keys = get_hub_keys()
    sig = keys.private_key.sign(message)
    return base64.b64encode(sig).decode("ascii"), keys.kid


def verify_message(message: bytes, signature_b64: str, *, public_key_pem: str | None = None) -> bool:
    """Verify an Ed25519 signature; optionally against an explicit public PEM."""
    try:
        raw = base64.b64decode(signature_b64.encode("ascii"), validate=True)
    except Exception:
        return False
    try:
        if public_key_pem:
            public = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
            if not isinstance(public, Ed25519PublicKey):
                return False
        else:
            public = get_hub_keys().public_key
        public.verify(raw, message)
        return True
    except Exception:
        return False


def well_known_hub_keys_document(*, issuer: str) -> dict:
    """JSON body for ``GET /.well-known/hub-keys``.

    The document is ``{"spec": "hub-keys/1", "issuer": <frontend origin>,
    "keys": [...]}``. Each key object carries ``kid``, ``algorithm``
    (Ed25519), ``publicKeyB64Url`` and ``publicKeyPem``. A key generated on
    first boot rather than loaded from the environment is marked
    ``"dev": true`` so a verifier can refuse it.
    """
    keys = get_hub_keys()
    entry: dict = {
        "kid": keys.kid,
        "algorithm": ALGORITHM,
        "publicKeyB64Url": keys.public_key_b64url,
        "publicKeyPem": keys.public_key_pem,
    }
    if not keys.from_env:
        entry["dev"] = True
    return {
        "spec": HUB_KEYS_SPEC,
        "issuer": issuer,
        "keys": [entry],
    }
