"""
Jarvis OS — Security Manager.

Provides:
- Fernet symmetric encryption at rest (dedicated JARVIS_ENCRYPTION_KEY)
- Transparent plaintext-to-encrypted migration helpers for OAuth tokens
- Scrypt password hashing and verification (stdlib, constant-time)
- RFC 7519 HS256 JWT access/refresh token signing and verification
- Role-Based Access Control (RBAC) policy checks
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

_ENC_PREFIX = "enc:v1:"
_EPHEMERAL_DEV_SEED = secrets.token_bytes(32)

ROLE_LEVELS: dict[str, int] = {
    "viewer": 10,
    "demo": 10,
    "customer": 20,
    "employee": 30,
    "user": 30,
    "manager": 40,
    "admin": 50,
}


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def _derive_fernet_key() -> bytes:
    raw_enc = os.environ.get("JARVIS_ENCRYPTION_KEY", "").strip()
    if raw_enc:
        try:
            decoded = base64.urlsafe_b64decode(raw_enc.encode("ascii"))
            if len(decoded) == 32:
                return raw_enc.encode("ascii")
        except Exception:
            pass
        return base64.urlsafe_b64encode(
            hashlib.sha256(b"jarvis-fernet-explicit-v1:" + raw_enc.encode("utf-8")).digest()
        )

    raw_secret = os.environ.get("JARVIS_SECRET_KEY", "").strip()
    if raw_secret:
        return base64.urlsafe_b64encode(
            hashlib.sha256(b"jarvis-fernet-v1:" + raw_secret.encode("utf-8")).digest()
        )

    return base64.urlsafe_b64encode(
        hashlib.sha256(b"jarvis-fernet-dev-v1:" + _EPHEMERAL_DEV_SEED).digest()
    )


def _derive_jwt_secret() -> bytes:
    raw_jwt = os.environ.get("JARVIS_JWT_SECRET", "").strip()
    if raw_jwt:
        return raw_jwt.encode("utf-8")
    raw_secret = os.environ.get("JARVIS_SECRET_KEY", "").strip()
    if raw_secret:
        return hashlib.sha256(b"jarvis-jwt-v1:" + raw_secret.encode("utf-8")).digest()
    return hashlib.sha256(b"jarvis-jwt-dev-v1:" + _EPHEMERAL_DEV_SEED).digest()


def hash_token(raw_token: str) -> str:
    """Compute a deterministic SHA-256 hex digest for session/device token storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    """Hash a password with scrypt and a random 16-byte salt."""
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters long")
    salt = secrets.token_bytes(16)
    n, r, p = 16384, 8, 1
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${_b64url_encode(salt)}${_b64url_encode(dk)}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    if not password or not stored_hash:
        return False
    try:
        scheme, n_s, r_s, p_s, salt_s, dk_s = stored_hash.split("$", 5)
        if scheme != "scrypt":
            return False
        salt = _b64url_decode(salt_s)
        expected = _b64url_decode(dk_s)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


class SecurityManager:
    """Centralized cryptographic, JWT, and RBAC service."""

    def _cipher(self) -> Fernet:
        return Fernet(_derive_fernet_key())

    def is_encrypted(self, value: str | None) -> bool:
        return bool(value and value.startswith(_ENC_PREFIX))

    def encrypt_key(self, plain_text_key: str) -> str:
        """Encrypt a secret string for database storage."""
        if not plain_text_key:
            return ""
        if self.is_encrypted(plain_text_key):
            return plain_text_key
        token = self._cipher().encrypt(plain_text_key.encode("utf-8")).decode("ascii")
        return f"{_ENC_PREFIX}{token}"

    def decrypt_key(self, encrypted_key: str) -> str:
        """Decrypt an encrypted secret string."""
        if not encrypted_key:
            return ""
        payload = (
            encrypted_key[len(_ENC_PREFIX) :]
            if encrypted_key.startswith(_ENC_PREFIX)
            else encrypted_key
        )
        return self._cipher().decrypt(payload.encode("ascii")).decode("utf-8")

    def decrypt_or_plaintext(self, value: str | None) -> str:
        """Decrypt prefixed secrets, or safely pass through legacy plaintext tokens."""
        if not value:
            return ""
        if self.is_encrypted(value):
            try:
                return self.decrypt_key(value)
            except InvalidToken as exc:
                raise ValueError("Failed to decrypt stored credential with current key") from exc
        return value

    # -- JWT (HS256, RFC 7519) ----------------------------------------------

    def create_access_token(
        self,
        *,
        user_id: int,
        username: str,
        role: str,
        organization_id: int | None = None,
        scopes: list[str] | None = None,
        ttl_minutes: int = 60,
        session_id: str | None = None,
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": "jarvis-os",
            "typ": "access",
            **({"sid": session_id} if session_id else {}),
            "sub": str(user_id),
            "username": username,
            "role": role,
            "org_id": organization_id,
            "scopes": scopes or [],
            "jti": secrets.token_hex(12),
            "iat": now,
            "exp": now + max(60, ttl_minutes * 60),
        }
        return self._encode_jwt(payload)

    def create_refresh_token(
        self,
        *,
        user_id: int,
        session_id: str,
        ttl_days: int = 7,
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": "jarvis-os",
            "typ": "refresh",
            "sub": str(user_id),
            "sid": session_id,
            "jti": secrets.token_hex(16),
            "iat": now,
            "exp": now + max(300, ttl_days * 86400),
        }
        return self._encode_jwt(payload)

    def _encode_jwt(self, payload: dict[str, Any]) -> str:
        header = {"alg": "HS256", "typ": "JWT"}
        header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        sig = hmac.new(_derive_jwt_secret(), signing_input, hashlib.sha256).digest()
        return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"

    def decode_token(self, token: str, *, expected_type: str = "access") -> dict[str, Any]:
        """Verify HS256 JWT signature, expiry, and token type."""
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed JWT")
        header_b64, payload_b64, sig_b64 = parts
        try:
            header = json.loads(_b64url_decode(header_b64))
            payload = json.loads(_b64url_decode(payload_b64))
            supplied_sig = _b64url_decode(sig_b64)
        except Exception as exc:
            raise ValueError("Invalid JWT encoding") from exc

        if not isinstance(header, dict) or not isinstance(payload, dict):
            raise ValueError("Invalid JWT claims")
        if header.get("alg") != "HS256":
            raise ValueError("Unsupported JWT algorithm")

        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(_derive_jwt_secret(), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(supplied_sig, expected_sig):
            raise ValueError("Invalid JWT signature")

        if payload.get("iss") != "jarvis-os" or type(payload.get("exp")) is not int:
            raise ValueError("Invalid issuer or expiry")
        exp = int(payload["exp"])
        if exp <= int(time.time()):
            raise ValueError("JWT expired")

        if expected_type and payload.get("typ") != expected_type:
            raise ValueError(f"Unexpected JWT type: {payload.get('typ')}")

        return payload

    # -- RBAC ---------------------------------------------------------------

    def verify_role(self, user_role: str, required_role: str) -> bool:
        """Check hierarchical role access."""
        user_level = ROLE_LEVELS.get(user_role, -1)
        required_level = ROLE_LEVELS.get(required_role, 999)
        return user_level >= required_level

    def has_any_role(self, user_role: str, allowed_roles: set[str] | tuple[str, ...]) -> bool:
        """Check explicit role membership or admin override."""
        return user_role == "admin" or user_role in allowed_roles


security_manager = SecurityManager()
