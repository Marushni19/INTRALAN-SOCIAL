"""Cryptographic and E2EE security tests."""

import pytest
from cryptography.exceptions import InvalidTag

from intrasocial.core.crypto import (
    create_access_token,
    decode_access_token,
    decrypt_message,
    decrypt_private_key,
    encrypt_message,
    encrypt_private_key,
    generate_identity_keypair,
    hash_password,
    verify_password,
)


def test_password_hashing_and_jwt() -> None:
    hashed = hash_password("StrongPass123!")
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass!", hashed) is False

    token = create_access_token(user_id=7, username="jdoe", role="member")
    claims = decode_access_token(token)
    assert claims["sub"] == "7"
    assert claims["username"] == "jdoe"
    assert claims["role"] == "member"


def test_private_key_wrapping_and_wrong_password() -> None:
    priv, _ = generate_identity_keypair()
    bundle = encrypt_private_key(priv, "MySecretPass99")
    unwrapped = decrypt_private_key(bundle, "MySecretPass99")
    assert unwrapped == priv

    with pytest.raises(InvalidTag):
        decrypt_private_key(bundle, "IncorrectPass")


def test_e2ee_tamper_and_wrong_key_rejection() -> None:
    alice_priv, alice_pub = generate_identity_keypair()
    bob_priv, bob_pub = generate_identity_keypair()
    eve_priv, _ = generate_identity_keypair()

    ct, nonce = encrypt_message(
        plaintext="Internal release checksum verified.",
        my_private_bytes=alice_priv,
        peer_public_b64=bob_pub,
        sender_id=1,
        recipient_id=2,
    )

    assert (
        decrypt_message(ct, nonce, bob_priv, alice_pub, sender_id=1, recipient_id=2)
        == "Internal release checksum verified."
    )

    # Eve cannot decrypt with her private key
    with pytest.raises(InvalidTag):
        decrypt_message(ct, nonce, eve_priv, alice_pub, sender_id=1, recipient_id=2)

    # Metadata AAD mismatch fails authentication
    with pytest.raises(InvalidTag):
        decrypt_message(ct, nonce, bob_priv, alice_pub, sender_id=99, recipient_id=2)
