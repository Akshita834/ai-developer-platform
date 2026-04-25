"""Bcrypt-based password hashing for user credentials."""

from __future__ import annotations

import hashlib
import logging

from passlib.context import CryptContext

logger = logging.getLogger(__name__)

# Bcrypt is limited to 72 bytes; pre-hash with SHA-256 to allow longer passwords
# while keeping stable encoding for the bcrypt step.
_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)


def _prehash(plain: str) -> str:
    """Return a 64-char hex string so bcrypt always receives a fixed-width input."""
    return hashlib.sha256(plain.encode("utf-8")).hexdigest()


def hash_password(plain_password: str) -> str:
    """
    Hash a plaintext password for storage in ``users.password_hash``.

    Internally, the password is SHA-256 hexdigested, then passed to bcrypt.
    """
    return _pwd.hash(_prehash(plain_password))


def verify_password(plain_password: str, password_hash: str) -> bool:
    """
    Return ``True`` if ``plain_password`` matches the stored ``password_hash``.
    """
    return _pwd.verify(_prehash(plain_password), password_hash)


__all__ = ["hash_password", "verify_password"]
