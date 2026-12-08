"""Cryptographic utilities: password hashing, JWT tokens, and X25519 + AES-256-GCM E2EE."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from intrasocial.config import JWT_ALGORITHM, JWT_EXPIRATION_MINUTES, JWT_SECRET, PBKDF2_ITERATIONS


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii")


def _b64decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data.encode("ascii"))


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and return '<salt_b64>$<digest_b64>'."""
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    salt_bytes = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt_bytes, PBKDF2_ITERATIONS
    )
    return f"{_b64encode(salt_bytes)}${_b64encode(digest)}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification of a password against a stored PBKDF2 hash."""
    try:
        salt_b64, digest_b64 = stored_hash.split("$", 1)
        salt_bytes = _b64decode(salt_b64)
        expected = _b64decode(digest_b64)
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt_bytes, PBKDF2_ITERATIONS
    )
    return hmac.compare_digest(candidate, expected)


def create_access_token(user_id: int, username: str, role: str) -> str:
    """Issue a signed JWT access token."""
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=JWT_EXPIRATION_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify and decode a JWT access token."""
    return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])


def generate_identity_keypair() -> tuple[bytes, str]:
    """Generate a new X25519 keypair, returning (raw_private_bytes, public_key_b64)."""
    priv = X25519PrivateKey.generate()
    priv_bytes = priv.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_bytes = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return priv_bytes, _b64encode(pub_bytes)


def encrypt_private_key(private_bytes: bytes, password: str) -> str:
    """Encrypt an X25519 private key with a password-derived AES-256-GCM key."""
    kdf_salt = os.urandom(16)
    wrapping_key = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), kdf_salt, PBKDF2_ITERATIONS
    )
    nonce = os.urandom(12)
    ciphertext = AESGCM(wrapping_key).encrypt(nonce, private_bytes, b"intrasocial-privkey-v1")
    return f"{_b64encode(kdf_salt)}${_b64encode(nonce)}${_b64encode(ciphertext)}"


def decrypt_private_key(encrypted_bundle: str, password: str) -> bytes:
    """Decrypt a stored X25519 private key bundle using the user's password."""
    salt_b64, nonce_b64, ct_b64 = encrypted_bundle.split("$", 2)
    wrapping_key = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), _b64decode(salt_b64), PBKDF2_ITERATIONS
    )
    return AESGCM(wrapping_key).decrypt(
        _b64decode(nonce_b64), _b64decode(ct_b64), b"intrasocial-privkey-v1"
    )


def public_key_fingerprint(public_key_b64: str) -> str:
    """Return a readable SHA-256 fingerprint for verifying a user's public key."""
    digest = hashlib.sha256(_b64decode(public_key_b64)).hexdigest().upper()
    return " ".join(digest[i : i + 4] for i in range(0, 32, 4))


def derive_shared_key(my_private_bytes: bytes, peer_public_b64: str) -> bytes:
    """Derive a symmetric 256-bit conversation key via X25519 ECDH and HKDF-SHA256."""
    my_priv = X25519PrivateKey.from_private_bytes(my_private_bytes)
    my_pub_bytes = my_priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    peer_pub_bytes = _b64decode(peer_public_b64)
    peer_pub = X25519PublicKey.from_public_bytes(peer_pub_bytes)
    shared_secret = my_priv.exchange(peer_pub)

    # Sort public keys so both participants derive identical HKDF info bytes.
    ordered = sorted([my_pub_bytes, peer_pub_bytes])
    info = b"intrasocial-e2ee-v1:" + ordered[0] + ordered[1]
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=info,
    ).derive(shared_secret)


def encrypt_message(
    plaintext: str,
    my_private_bytes: bytes,
    peer_public_b64: str,
    sender_id: int,
    recipient_id: int,
    key_version: int = 1,
) -> tuple[str, str]:
    """Encrypt a direct message with AES-256-GCM, returning (ciphertext_b64, nonce_b64)."""
    aes_key = derive_shared_key(my_private_bytes, peer_public_b64)
    nonce = os.urandom(12)
    aad = f"{sender_id}:{recipient_id}:{key_version}".encode("ascii")
    ciphertext = AESGCM(aes_key).encrypt(nonce, plaintext.encode("utf-8"), aad)
    return _b64encode(ciphertext), _b64encode(nonce)


def decrypt_message(
    ciphertext_b64: str,
    nonce_b64: str,
    my_private_bytes: bytes,
    peer_public_b64: str,
    sender_id: int,
    recipient_id: int,
    key_version: int = 1,
) -> str:
    """Decrypt an AES-256-GCM direct message and verify sender/recipient metadata."""
    aes_key = derive_shared_key(my_private_bytes, peer_public_b64)
    aad = f"{sender_id}:{recipient_id}:{key_version}".encode("ascii")
    plaintext_bytes = AESGCM(aes_key).decrypt(
        _b64decode(nonce_b64), _b64decode(ciphertext_b64), aad
    )
    return plaintext_bytes.decode("utf-8")
