"""Unit tests for OOP domain models: User, Post, Comment, Message."""

import pytest

from intrasocial.core.crypto import generate_identity_keypair
from intrasocial.models.domain import Comment, Message, Post, User, UserRole


def test_user_roles_and_profile_update() -> None:
    _, pub = generate_identity_keypair()
    admin = User(id=1, username="Alice.Admin", display_name="Alice Admin", role=UserRole.ADMIN, public_key=pub)
    member = User(id=2, username="bob", display_name="Bob User", role="member", public_key=pub)

    assert admin.username == "alice.admin"
    assert admin.is_admin() is True
    assert admin.can_moderate() is True
    assert member.is_admin() is False
    assert member.can_moderate() is False
    assert len(admin.fingerprint().split()) == 8

    member.update_profile(display_name="Bob Updated", department="Engineering", bio="Backend dev")
    d = member.to_dict()
    assert d["display_name"] == "Bob Updated"
    assert d["department"] == "Engineering"
    assert d["bio"] == "Backend dev"


def test_post_and_comment_validation() -> None:
    post = Post(id=10, author_id=1, content="Quarterly planning starts Monday.", category="Announcement")
    comment = Comment(id=5, post_id=10, author_id=2, content="Confirmed attendance.")
    post.add_comment(comment)
    assert post.comment_count == 1
    assert post.to_dict()["comments"][0]["content"] == "Confirmed attendance."

    post.edit_content("Updated schedule: Tuesday.", new_category="Operations")
    assert post.category == "Operations"

    with pytest.raises(ValueError):
        Post(id=11, author_id=1, content="   ", category="General")
    with pytest.raises(ValueError):
        Post(id=12, author_id=1, content="Valid", category="InvalidCat")


def test_message_oop_e2ee_roundtrip() -> None:
    alice_priv, alice_pub = generate_identity_keypair()
    bob_priv, bob_pub = generate_identity_keypair()

    msg = Message.create_encrypted(
        sender_id=1,
        recipient_id=2,
        plaintext="Confidential LAN deployment key: rotate at 18:00.",
        sender_private_bytes=alice_priv,
        sender_public_b64=alice_pub,
        recipient_public_b64=bob_pub,
    )
    assert msg.ciphertext
    assert "rotate" not in msg.ciphertext
    assert msg.decrypt_with_key(bob_priv, alice_pub) == "Confidential LAN deployment key: rotate at 18:00."
    assert msg.decrypt_with_key(alice_priv, bob_pub) == "Confidential LAN deployment key: rotate at 18:00."
