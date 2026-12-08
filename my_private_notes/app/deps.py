"""FastAPI dependencies for session authentication and inactivity enforcement."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.database import get_db
from app.security import hash_token, unwrap_session_dek, utc_now, utc_now_iso

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthenticatedContext:
    """Holds the authenticated user metadata and unlocked in-session DEK."""

    user_id: int
    email: str
    full_name: str
    theme_preference: str
    inactivity_minutes: int
    token_hash: str
    dek: bytes

    def public_user(self) -> dict[str, object]:
        return {
            "id": self.user_id,
            "email": self.email,
            "full_name": self.full_name,
            "theme_preference": self.theme_preference,
            "inactivity_minutes": self.inactivity_minutes,
        }


async def get_current_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedContext:
    """Validate Bearer session token, enforce inactivity timeout, and unwrap DEK."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    token_digest = hash_token(credentials.credentials)
    now = utc_now()

    async with get_db() as db:
        row = await (
            await db.execute(
                """
                SELECT
                    s.token_hash,
                    s.encrypted_session_dek,
                    s.last_active_at,
                    u.id AS user_id,
                    u.email,
                    u.full_name,
                    u.theme_preference,
                    u.inactivity_minutes
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_digest,),
            )
        ).fetchone()

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session. Please sign in again.",
            )

        last_active = datetime.fromisoformat(str(row["last_active_at"]))
        idle_limit = timedelta(minutes=int(row["inactivity_minutes"]))
        if now - last_active > idle_limit:
            await db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_digest,))
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired due to inactivity. Please sign in again.",
            )

        await db.execute(
            "UPDATE sessions SET last_active_at = ? WHERE token_hash = ?",
            (utc_now_iso(), token_digest),
        )
        await db.commit()

    try:
        dek = unwrap_session_dek(str(row["encrypted_session_dek"]))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unable to unlock session key. Please sign in again.",
        ) from exc

    return AuthenticatedContext(
        user_id=int(row["user_id"]),
        email=str(row["email"]),
        full_name=str(row["full_name"]),
        theme_preference=str(row["theme_preference"]),
        inactivity_minutes=int(row["inactivity_minutes"]),
        token_hash=token_digest,
        dek=dek,
    )
