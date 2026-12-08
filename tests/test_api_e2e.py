"""End-to-end integration tests for the IntraSocial REST API and E2EE flow."""

from pathlib import Path

import httpx
import pytest

import intrasocial.config as cfg
import intrasocial.core.database as db_mod
from intrasocial.api.main import app
from intrasocial.core.crypto import (
    decrypt_private_key,
    encrypt_private_key,
    generate_identity_keypair,
)
from intrasocial.models.domain import Message


@pytest.mark.asyncio
async def test_full_end_to_end_platform_workflow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = tmp_path / "e2e.db"
    monkeypatch.setattr(cfg, "DB_PATH", test_db)
    monkeypatch.setattr(db_mod, "DB_PATH", test_db)
    await db_mod.init_db(test_db)

    alice_priv, alice_pub = generate_identity_keypair()
    bob_priv, bob_pub = generate_identity_keypair()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Register Alice (first user -> admin) and Bob (member)
        r_alice = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "alice",
                "display_name": "Alice Lead",
                "password": "AlicePassword1",
                "department": "Engineering",
                "public_key": alice_pub,
                "encrypted_private_key": encrypt_private_key(alice_priv, "AlicePassword1"),
            },
        )
        assert r_alice.status_code == 201
        alice_data = r_alice.json()
        assert alice_data["user"]["role"] == "admin"
        alice_headers = {"Authorization": f"Bearer {alice_data['access_token']}"}

        r_bob = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "bob",
                "display_name": "Bob Ops",
                "password": "BobPassword1",
                "department": "Operations",
                "public_key": bob_pub,
                "encrypted_private_key": encrypt_private_key(bob_priv, "BobPassword1"),
            },
        )
        assert r_bob.status_code == 201
        bob_data = r_bob.json()
        assert bob_data["user"]["role"] == "member"
        bob_headers = {"Authorization": f"Bearer {bob_data['access_token']}"}

        # 2. Alice publishes a post, Bob likes and comments
        r_post = await client.post(
            "/api/v1/posts",
            headers=alice_headers,
            json={"content": "LAN maintenance window at 22:00.", "category": "Announcement"},
        )
        assert r_post.status_code == 201
        post_id = r_post.json()["id"]

        r_like = await client.post(f"/api/v1/posts/{post_id}/like", headers=bob_headers)
        assert r_like.status_code == 200
        assert r_like.json()["like_count"] == 1

        r_comment = await client.post(
            f"/api/v1/posts/{post_id}/comments",
            headers=bob_headers,
            json={"content": "Operations acknowledged."},
        )
        assert r_comment.status_code == 201

        r_feed = await client.get("/api/v1/posts", headers=bob_headers)
        assert r_feed.status_code == 200
        feed_items = r_feed.json()["items"]
        assert len(feed_items) == 1
        assert feed_items[0]["comment_count"] == 1
        assert feed_items[0]["like_count"] == 1

        # 3. Bob cannot delete Alice's post (ownership decorator)
        r_forbidden_del = await client.delete(f"/api/v1/posts/{post_id}", headers=bob_headers)
        assert r_forbidden_del.status_code == 403

        # 4. RBAC check: Bob (member) cannot create webhooks; Alice (admin) can
        r_hook_deny = await client.post(
            "/api/v1/integrations/webhooks",
            headers=bob_headers,
            json={"name": "Monitor", "target_url": "http://127.0.0.1:9999/hook"},
        )
        assert r_hook_deny.status_code == 403

        r_hook_ok = await client.post(
            "/api/v1/integrations/webhooks",
            headers=alice_headers,
            json={"name": "Monitor", "target_url": "http://127.0.0.1:9999/hook"},
        )
        assert r_hook_ok.status_code == 201

        # 5. End-to-End Encrypted DM: Alice -> Bob
        secret_note = "Server rack pin code is 4920."
        encrypted_msg = Message.create_encrypted(
            sender_id=alice_data["user"]["id"],
            recipient_id=bob_data["user"]["id"],
            plaintext=secret_note,
            sender_private_bytes=alice_priv,
            sender_public_b64=alice_pub,
            recipient_public_b64=bob_pub,
        )
        r_dm = await client.post(
            "/api/v1/messages",
            headers=alice_headers,
            json={
                "recipient_id": encrypted_msg.recipient_id,
                "ciphertext": encrypted_msg.ciphertext,
                "nonce": encrypted_msg.nonce,
                "sender_pub_key": encrypted_msg.sender_pub_key,
                "key_version": encrypted_msg.key_version,
            },
        )
        assert r_dm.status_code == 201

        # Verify SQLite stores only ciphertext, never plaintext
        async with db_mod.get_db(test_db) as db:
            db_row = await (await db.execute("SELECT ciphertext FROM messages LIMIT 1")).fetchone()
            assert secret_note not in str(db_row["ciphertext"])

        # Bob logs in, unlocks private key with password, and decrypts Alice's message
        r_bob_login = await client.post(
            "/api/v1/auth/login",
            json={"username": "bob", "password": "BobPassword1"},
        )
        assert r_bob_login.status_code == 200
        unlocked_bob_priv = decrypt_private_key(
            r_bob_login.json()["encrypted_private_key"], "BobPassword1"
        )
        r_convo = await client.get(
            f"/api/v1/messages/conversation/{alice_data['user']['id']}",
            headers=bob_headers,
        )
        assert r_convo.status_code == 200
        msg_row = r_convo.json()[0]
        bob_msg = Message(
            id=msg_row["id"],
            sender_id=msg_row["sender_id"],
            recipient_id=msg_row["recipient_id"],
            ciphertext=msg_row["ciphertext"],
            nonce=msg_row["nonce"],
            sender_pub_key=msg_row["sender_pub_key"],
            key_version=msg_row["key_version"],
            created_at=msg_row["created_at"],
        )
        assert bob_msg.decrypt_with_key(unlocked_bob_priv, alice_pub) == secret_note
