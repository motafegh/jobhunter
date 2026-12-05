"""Versioned password-encrypted ledger envelope; no filesystem or secret persistence."""

from __future__ import annotations

import os

from cryptography.exceptions import InvalidTag, UnsupportedAlgorithm
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

# Version 1 fixes all algorithms and costs. No attacker-controlled KDF parameters.
_MAGIC = b"JHLEDGER\x01"
_SALT_BYTES = 16
_NONCE_BYTES = 12
_TAG_BYTES = 16
_HEADER_BYTES = len(_MAGIC) + _SALT_BYTES + _NONCE_BYTES
ENVELOPE_OVERHEAD = _HEADER_BYTES + _TAG_BYTES


class EncryptionRefused(ValueError):
    """A safe, content-free failure of the encrypted backup operation."""


def _cipher(password: str, salt: bytes) -> AESGCM:
    try:
        encoded = password.encode("utf-8")
        if not encoded or len(encoded) > 1024:
            raise EncryptionRefused("Enter a nonempty passphrase of at most 1024 UTF-8 bytes.")
        key = Scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(encoded)
        return AESGCM(key)
    except (UnsupportedAlgorithm, MemoryError, UnicodeError) as exc:
        raise EncryptionRefused("Password derivation is unavailable.") from exc


def encrypt(payload: bytes, password: str) -> bytes:
    if len(password) < 12:
        raise EncryptionRefused("Use a passphrase of at least 12 characters for a new backup.")
    salt = os.urandom(_SALT_BYTES)
    nonce = os.urandom(_NONCE_BYTES)
    header = _MAGIC + salt + nonce
    try:
        return header + _cipher(password, salt).encrypt(nonce, payload, header)
    except (UnsupportedAlgorithm, OverflowError, MemoryError) as exc:
        raise EncryptionRefused("Encrypted backup creation failed.") from exc


def decrypt(envelope: bytes, password: str) -> bytes:
    if len(envelope) <= ENVELOPE_OVERHEAD or not envelope.startswith(_MAGIC):
        raise EncryptionRefused("Unsupported or truncated encrypted ledger backup.")
    header = envelope[:_HEADER_BYTES]
    salt = header[len(_MAGIC) : len(_MAGIC) + _SALT_BYTES]
    nonce = header[-_NONCE_BYTES:]
    try:
        return _cipher(password, salt).decrypt(nonce, envelope[_HEADER_BYTES:], header)
    except InvalidTag as exc:
        raise EncryptionRefused(
            "Encrypted backup authentication failed (wrong password or damage)."
        ) from exc
    except (UnsupportedAlgorithm, OverflowError, MemoryError) as exc:
        raise EncryptionRefused("Encrypted backup cannot be opened safely.") from exc
