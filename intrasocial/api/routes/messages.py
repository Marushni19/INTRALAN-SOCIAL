"""REST API routes for zero-knowledge E2EE direct messaging."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from intrasocial.api.deps import get_current_user
from intrasocial.core.database import get_db
from intrasocial.core.decorators import require_auth
from intrasocial.models.domain import Message, User, utc_now_iso

router = APIRouter(prefix="/messages", tags=["Encrypted Direct Messages"])


class SendEncryptedMessageRequest(BaseModel):
    recipient_id: int = Field(gt=0)
    ciphertext: str = Field(min_length=8)
    nonce: str = Field(min_length=8)
    sender_pub_key: str = Field(min_length=16)
    key_version: int = Field(default=1, ge=1)


@router.post("", status_code=status.HTTP_201_CREATED)
@require_auth
async def send_encrypted_message(
    body: SendEncryptedMessageRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Relay and store an AES-256-GCM ciphertext payload without inspecting plaintext."""
    if body.recipient_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot send a direct message to yourself.",
        )

    now = utc_now_iso()
    async with get_db() as db:
        peer = await (
            await db.execute(
                "SELECT id FROM users WHERE id = ? AND is_active = 1", (body.recipient_id,)
            )
        ).fetchone()
        if peer is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Recipient not found.",
            )

        cursor = await db.execute(
            """
            INSERT INTO messages (
                sender_id, recipient_id, ciphertext, nonce, sender_pub_key, key_version, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                current_user.id,
                body.recipient_id,
                body.ciphertext,
                body.nonce,
                body.sender_pub_key,
                body.key_version,
                now,
            ),
        )
        msg_id = int(cursor.lastrowid)
        await db.commit()

    msg = Message(
        id=msg_id,
        sender_id=current_user.id,
        recipient_id=body.recipient_id,
        ciphertext=body.ciphertext,
        nonce=body.nonce,
        sender_pub_key=body.sender_pub_key,
        key_version=body.key_version,
        created_at=now,
    )
    return msg.to_dict()


@router.get("/conversation/{peer_id}")
@require_auth
async def get_conversation(
    peer_id: int,
    current_user: User = Depends(get_current_user),
) -> list[dict[str, object]]:
    """Return encrypted message records between the current user and peer_id."""
    async with get_db() as db:
        cursor = await db.execute(
            """
            SELECT * FROM messages
            WHERE (sender_id = ? AND recipient_id = ?)
               OR (sender_id = ? AND recipient_id = ?)
            ORDER BY id ASC
            LIMIT 200
            """,
            (current_user.id, peer_id, peer_id, current_user.id),
        )
        rows = await cursor.fetchall()
    return [Message.from_row(row).to_dict() for row in rows]
