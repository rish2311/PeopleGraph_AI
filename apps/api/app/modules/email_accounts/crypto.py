"""Encrypt OAuth tokens at rest with Fernet."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


class CryptoError(Exception):
    def __init__(self, message: str, *, status_code: int = 500):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _fernet_key(secret: str) -> bytes:
    if not secret.strip():
        raise CryptoError("TOKEN_ENCRYPTION_KEY is not configured.", status_code=500)
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_secret(secret: str, value: str) -> str:
    token = Fernet(_fernet_key(secret)).encrypt(value.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_secret(secret: str, value: str) -> str:
    try:
        return Fernet(_fernet_key(secret)).decrypt(value.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise CryptoError("Stored token could not be decrypted.", status_code=500) from exc


def sign_state(secret: str, payload: dict[str, Any], *, ttl_seconds: int = 600) -> str:
    body = dict(payload)
    body["exp"] = int(time.time()) + ttl_seconds
    raw = base64.urlsafe_b64encode(json.dumps(body, separators=(",", ":")).encode("utf-8")).decode("utf-8")
    sig = hmac.new(_fernet_key(secret), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_state(secret: str, state: str) -> dict[str, Any]:
    try:
        raw, sig = state.rsplit(".", 1)
    except ValueError as exc:
        raise CryptoError("Invalid OAuth state.", status_code=400) from exc
    expected = hmac.new(_fernet_key(secret), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise CryptoError("Invalid OAuth state signature.", status_code=400)
    try:
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("utf-8")).decode("utf-8"))
    except (ValueError, json.JSONDecodeError) as exc:
        raise CryptoError("Invalid OAuth state payload.", status_code=400) from exc
    if int(payload.get("exp", 0)) < int(time.time()):
        raise CryptoError("OAuth state expired. Start the connection again.", status_code=400)
    return payload
