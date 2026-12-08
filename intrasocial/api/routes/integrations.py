"""REST API routes for LAN status, external webhook integrations, and audit logs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from intrasocial import __version__
from intrasocial.api.deps import get_current_user
from intrasocial.config import API_PORT, UI_PORT, get_lan_ip
from intrasocial.core.database import get_db
from intrasocial.core.decorators import audit_log, require_auth, require_role
from intrasocial.models.domain import User, UserRole, utc_now_iso

router = APIRouter(prefix="/integrations", tags=["Integrations & Admin"])


class CreateWebhookRequest(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    target_url: str = Field(min_length=8, max_length=300)
    event_type: str = Field(default="post.created", max_length=40)
    secret_token: str = Field(default="", max_length=128)


@router.get("/status")
@require_auth
async def lan_status(current_user: User = Depends(get_current_user)) -> dict[str, object]:
    """Return live LAN telemetry and platform counters."""
    async with get_db() as db:
        users_cnt = (await (await db.execute("SELECT COUNT(*) AS c FROM users WHERE is_active = 1")).fetchone())["c"]
        posts_cnt = (await (await db.execute("SELECT COUNT(*) AS c FROM posts")).fetchone())["c"]
        msgs_cnt = (await (await db.execute("SELECT COUNT(*) AS c FROM messages")).fetchone())["c"]
    return {
        "version": __version__,
        "lan_ip": get_lan_ip(),
        "api_port": API_PORT,
        "ui_port": UI_PORT,
        "active_users": int(users_cnt),
        "total_posts": int(posts_cnt),
        "encrypted_messages": int(msgs_cnt),
        "e2ee_cipher": "X25519 + HKDF-SHA256 + AES-256-GCM",
    }


@router.get("/webhooks")
@require_auth
@require_role(UserRole.ADMIN, UserRole.MODERATOR)
async def list_webhooks(
    current_user: User = Depends(get_current_user),
) -> list[dict[str, object]]:
    """List configured outbound LAN webhooks."""
    async with get_db() as db:
        cursor = await db.execute(
            "SELECT id, name, target_url, event_type, enabled, created_at FROM webhooks ORDER BY id DESC"
        )
        rows = await cursor.fetchall()
    return [dict(row) for row in rows]


@router.post("/webhooks", status_code=status.HTTP_201_CREATED)
@require_auth
@require_role(UserRole.ADMIN)
@audit_log("webhook.created")
async def create_webhook(
    body: CreateWebhookRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Register an outbound LAN webhook endpoint."""
    url = body.target_url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook target_url must start with http:// or https://.",
        )
    now = utc_now_iso()
    async with get_db() as db:
        cursor = await db.execute(
            """
            INSERT INTO webhooks (name, target_url, event_type, secret_token, enabled, created_by, created_at)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (body.name.strip(), url, body.event_type.strip(), body.secret_token, current_user.id, now),
        )
        hook_id = int(cursor.lastrowid)
        await db.commit()
    return {
        "id": hook_id,
        "name": body.name.strip(),
        "target_url": url,
        "event_type": body.event_type.strip(),
        "enabled": 1,
        "created_at": now,
    }


@router.delete("/webhooks/{hook_id}", status_code=status.HTTP_204_NO_CONTENT)
@require_auth
@require_role(UserRole.ADMIN)
@audit_log("webhook.deleted")
async def delete_webhook(
    hook_id: int,
    current_user: User = Depends(get_current_user),
) -> None:
    """Remove an outbound webhook."""
    async with get_db() as db:
        cursor = await db.execute("DELETE FROM webhooks WHERE id = ?", (hook_id,))
        await db.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found.")


@router.get("/audit")
@require_auth
@require_role(UserRole.ADMIN, UserRole.MODERATOR)
async def list_audit_logs(
    current_user: User = Depends(get_current_user),
) -> list[dict[str, object]]:
    """Return the most recent security and moderation audit events."""
    async with get_db() as db:
        cursor = await db.execute(
            "SELECT id, user_id, username, action, detail, created_at FROM audit_logs ORDER BY id DESC LIMIT 50"
        )
        rows = await cursor.fetchall()
    return [dict(row) for row in rows]
