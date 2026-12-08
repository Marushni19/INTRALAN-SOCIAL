"""End-to-end tests for My Private Notes: auth, encryption, isolation, reset, and idle logout."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

import app.config as cfg
import app.database as db_mod
from app.main import app
from app.security import hash_token


@pytest.mark.asyncio
async def test_complete_secure_notes_lifecycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_db = tmp_path / "notes_e2e.db"
    monkeypatch.setattr(cfg, "DB_PATH", test_db)
    monkeypatch.setattr(db_mod, "DB_PATH", test_db)
    await db_mod.init_db(test_db)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Register User A with simple username + password
        r_reg_a = await client.post(
            "/api/auth/register",
            json={
                "username": "Alice",
                "full_name": "Alice Mercer",
                "password": "StrongPassword1",
            },
        )
        assert r_reg_a.status_code == 201
        reg_a = r_reg_a.json()
        assert reg_a["user"]["username"] == "alice"
        assert "password_hash" not in reg_a["user"]
        assert "wrapped_dek_pw" not in reg_a["user"]
        headers_a = {"Authorization": f"Bearer {reg_a['access_token']}"}

        # 2. Create note with rich HTML (including XSS payload to test sanitization)
        secret_title = "Bank Vault Master Combination"
        secret_body = "Code is 8842-ALPHA"
        r_note = await client.post(
            "/api/notes",
            headers=headers_a,
            json={
                "title": secret_title,
                "content_html": f"<p>{secret_body}</p><script>alert('xss')</script><p onclick='evil()'>Safe</p>",
                "category": "Security",
                "tags": ["vault", "priority"],
                "is_favorite": True,
            },
        )
        assert r_note.status_code == 201
        note_a = r_note.json()
        note_id = note_a["id"]
        assert note_a["title"] == secret_title
        assert secret_body in note_a["content_html"]
        assert "<script>" not in note_a["content_html"]
        assert "onclick" not in note_a["content_html"]

        # 3. Verify database stores encrypted ciphertext (no plaintext title/body in SQLite)
        async with db_mod.get_db(test_db) as db:
            raw_row = await (
                await db.execute(
                    "SELECT encrypted_title, encrypted_content FROM notes WHERE id = ?",
                    (note_id,),
                )
            ).fetchone()
            assert secret_title not in str(raw_row["encrypted_title"])
            assert secret_body not in str(raw_row["encrypted_content"])

        # 4. Edit note, search by title/content, favorite & archive toggles
        r_edit = await client.put(
            f"/api/notes/{note_id}",
            headers=headers_a,
            json={
                "title": "Updated Vault Combination",
                "content_html": "<p>Updated code 9910-BRAVO</p>",
                "tags": ["vault", "updated"],
            },
        )
        assert r_edit.status_code == 200
        assert r_edit.json()["title"] == "Updated Vault Combination"

        r_search = await client.get("/api/notes", headers=headers_a, params={"q": "9910-BRAVO"})
        assert r_search.status_code == 200
        assert len(r_search.json()) == 1

        r_arch = await client.patch(f"/api/notes/{note_id}/archive", headers=headers_a)
        assert r_arch.status_code == 200
        assert r_arch.json()["is_archived"] is True

        r_arch_list = await client.get("/api/notes", headers=headers_a, params={"view": "archived"})
        assert len(r_arch_list.json()) == 1

        # Restore from archive
        await client.patch(f"/api/notes/{note_id}/archive", headers=headers_a)

        # 5. Register User B and verify strict owner isolation (User B cannot access User A's note)
        r_reg_b = await client.post(
            "/api/auth/register",
            json={
                "username": "bob_reader",
                "full_name": "Bob Reader",
                "password": "BobPassword2",
            },
        )
        assert r_reg_b.status_code == 201
        headers_b = {"Authorization": f"Bearer {r_reg_b.json()['access_token']}"}

        assert (await client.get(f"/api/notes/{note_id}", headers=headers_b)).status_code == 404
        assert (
            await client.put(
                f"/api/notes/{note_id}",
                headers=headers_b,
                json={"title": "Hijacked"},
            )
        ).status_code == 404
        assert (await client.delete(f"/api/notes/{note_id}", headers=headers_b)).status_code == 404

        # 6. Password reset flow preserves User A's encrypted notes
        r_reset_req = await client.post(
            "/api/auth/password-reset/request",
            json={"username": "alice"},
        )
        assert r_reset_req.status_code == 200
        reset_code = r_reset_req.json()["local_reset_token"]

        r_reset_conf = await client.post(
            "/api/auth/password-reset/confirm",
            json={
                "username": "alice",
                "reset_token": reset_code,
                "new_password": "NewStrongPassword9",
            },
        )
        assert r_reset_conf.status_code == 200

        # Old session was invalidated by password reset
        assert (await client.get("/api/notes", headers=headers_a)).status_code == 401

        # Login with new password and confirm encrypted note still decrypts intact
        r_login_new = await client.post(
            "/api/auth/login",
            json={"username": "alice", "password": "NewStrongPassword9"},
        )
        assert r_login_new.status_code == 200
        new_token = r_login_new.json()["access_token"]
        new_headers_a = {"Authorization": f"Bearer {new_token}"}

        r_fetched = await client.get(f"/api/notes/{note_id}", headers=new_headers_a)
        assert r_fetched.status_code == 200
        assert "9910-BRAVO" in r_fetched.json()["content_html"]

        # 7. Simulate inactivity expiration (> 15 minutes) and verify automatic logout
        stale_ts = (datetime.now(timezone.utc) - timedelta(minutes=25)).isoformat()
        async with db_mod.get_db(test_db) as db:
            await db.execute(
                "UPDATE sessions SET last_active_at = ? WHERE token_hash = ?",
                (stale_ts, hash_token(new_token)),
            )
            await db.commit()

        r_expired = await client.get("/api/notes", headers=new_headers_a)
        assert r_expired.status_code == 401
        assert "inactivity" in r_expired.json()["detail"].lower()

        # 8. Login again, delete note, and logout cleanly
        r_login_again = await client.post(
            "/api/auth/login",
            json={"username": "alice", "password": "NewStrongPassword9"},
        )
        fresh_headers = {"Authorization": f"Bearer {r_login_again.json()['access_token']}"}
        assert (await client.delete(f"/api/notes/{note_id}", headers=fresh_headers)).status_code == 204
        assert (await client.get(f"/api/notes/{note_id}", headers=fresh_headers)).status_code == 404
        assert (await client.post("/api/auth/logout", headers=fresh_headers)).status_code == 204
        assert (await client.get("/api/auth/me", headers=fresh_headers)).status_code == 401
