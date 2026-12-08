"""Authentication, session management, preferences, and password reset routes."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.config import (
    DEFAULT_INACTIVITY_MINUTES,
    EXPOSE_LOCAL_RESET_TOKEN,
    PASSWORD_RESET_TTL_MINUTES,
)
from app.database import get_db
from app.deps import AuthenticatedContext, get_current_context
from app.security import (
    generate_dek,
    hash_secret,
    hash_token,
    normalize_username,
    unwrap_dek,
    unwrap_session_dek,
    utc_now,
    utc_now_iso,
    validate_password_strength,
    verify_secret,
    wrap_dek,
    wrap_session_dek,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=160)
    email: str | None = Field(default=None, min_length=3, max_length=160)
    full_name: str | None = Field(default=None, max_length=80)
    password: str = Field(min_length=4, max_length=128)


class LoginRequest(BaseModel):
    username: str | None = Field(default=None, min_length=1, max_length=160)
    email: str | None = Field(default=None, min_length=1, max_length=160)
    password: str = Field(min_length=1, max_length=128)


class PreferencesUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=80)
    theme_preference: str | None = Field(default=None)
    inactivity_minutes: int | None = Field(default=None, ge=1, le=240)


class PasswordResetRequest(BaseModel):
    username: str | None = None
    email: str | None = None


class PasswordResetConfirmRequest(BaseModel):
    username: str | None = None
    email: str | None = None
    reset_token: str = Field(min_length=6, max_length=128)
    new_password: str = Field(min_length=4, max_length=128)


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_user(body: RegisterRequest) -> dict[str, object]:
    """Create a new user account with username + password and issue an active session."""
    raw_identifier = body.username or body.email or ""
    try:
        username = normalize_username(raw_identifier)
        validate_password_strength(body.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    full_name = (body.full_name or "").strip() or username

    dek = generate_dek()
    pw_hash = hash_secret(body.password)
    wrapped_pw = wrap_dek(dek, body.password)
    wrapped_rec = wrap_session_dek(dek)
    now = utc_now_iso()

    session_token = secrets.token_urlsafe(36)
    token_digest = hash_token(session_token)
    session_dek_bundle = wrap_session_dek(dek)

    async with get_db() as db:
        existing = await (await db.execute("SELECT id FROM users WHERE email = ?", (username,))).fetchone()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This username is already taken.",
            )

        cursor = await db.execute(
            """
            INSERT INTO users (
                email, full_name, password_hash, recovery_hash,
                wrapped_dek_pw, wrapped_dek_recovery, theme_preference,
                inactivity_minutes, created_at, updated_at
            )
            VALUES (?, ?, ?, '', ?, ?, 'light', ?, ?, ?)
            """,
            (
                username,
                full_name,
                pw_hash,
                wrapped_pw,
                wrapped_rec,
                DEFAULT_INACTIVITY_MINUTES,
                now,
                now,
            ),
        )
        user_id = int(cursor.lastrowid)

        await db.execute(
            """
            INSERT INTO sessions (token_hash, user_id, encrypted_session_dek, last_active_at, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (token_digest, user_id, session_dek_bundle, now, now),
        )
        await db.commit()

    return {
        "access_token": session_token,
        "token_type": "bearer",
        "user": {
            "id": user_id,
            "username": username,
            "email": username,
            "full_name": full_name,
            "theme_preference": "light",
            "inactivity_minutes": DEFAULT_INACTIVITY_MINUTES,
        },
    }


@router.post("/login")
async def login_user(body: LoginRequest) -> dict[str, object]:
    """Verify username and password, unwrap user DEK, and start an authenticated session."""
    raw_identifier = body.username or body.email or ""
    try:
        username = normalize_username(raw_identifier)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    async with get_db() as db:
        row = await (await db.execute("SELECT * FROM users WHERE email = ?", (username,))).fetchone()
        if row is None or not verify_secret(body.password, str(row["password_hash"])):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password.",
            )

        try:
            dek = unwrap_dek(str(row["wrapped_dek_pw"]), body.password)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to unlock user encryption key.",
            ) from exc

        session_token = secrets.token_urlsafe(36)
        token_digest = hash_token(session_token)
        now = utc_now_iso()
        await db.execute(
            """
            INSERT INTO sessions (token_hash, user_id, encrypted_session_dek, last_active_at, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (token_digest, int(row["id"]), wrap_session_dek(dek), now, now),
        )
        await db.commit()

    return {
        "access_token": session_token,
        "token_type": "bearer",
        "user": {
            "id": int(row["id"]),
            "username": str(row["email"]),
            "email": str(row["email"]),
            "full_name": str(row["full_name"]),
            "theme_preference": str(row["theme_preference"]),
            "inactivity_minutes": int(row["inactivity_minutes"]),
        },
    }


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout_user(ctx: AuthenticatedContext = Depends(get_current_context)) -> None:
    """Terminate the current authenticated session."""
    async with get_db() as db:
        await db.execute("DELETE FROM sessions WHERE token_hash = ?", (ctx.token_hash,))
        await db.commit()


@router.get("/me")
async def get_me(ctx: AuthenticatedContext = Depends(get_current_context)) -> dict[str, object]:
    """Return current user profile without exposing sensitive credentials or keys."""
    data = ctx.public_user()
    data["username"] = ctx.email
    return data


@router.patch("/preferences")
async def update_preferences(
    body: PreferencesUpdateRequest,
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> dict[str, object]:
    """Update profile name, light/dark theme, or inactivity timeout."""
    full_name = body.full_name.strip() if body.full_name is not None else ctx.full_name
    theme = ctx.theme_preference
    if body.theme_preference is not None:
        if body.theme_preference not in ("light", "dark"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Theme must be 'light' or 'dark'.",
            )
        theme = body.theme_preference
    idle_mins = (
        body.inactivity_minutes
        if body.inactivity_minutes is not None
        else ctx.inactivity_minutes
    )

    now = utc_now_iso()
    async with get_db() as db:
        await db.execute(
            """
            UPDATE users
            SET full_name = ?, theme_preference = ?, inactivity_minutes = ?, updated_at = ?
            WHERE id = ?
            """,
            (full_name, theme, idle_mins, now, ctx.user_id),
        )
        await db.commit()

    return {
        "id": ctx.user_id,
        "username": ctx.email,
        "email": ctx.email,
        "full_name": full_name,
        "theme_preference": theme,
        "inactivity_minutes": idle_mins,
    }


@router.post("/session/ping")
async def ping_session(ctx: AuthenticatedContext = Depends(get_current_context)) -> dict[str, str]:
    """Keep active session alive when user confirms activity."""
    return {"status": "active", "last_active_at": utc_now_iso()}


@router.post("/password-reset/request")
async def request_password_reset(body: PasswordResetRequest) -> dict[str, object]:
    """Issue a time-limited password reset code for an existing account."""
    raw_identifier = body.username or body.email or ""
    try:
        username = normalize_username(raw_identifier)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    raw_code = "".join(str(secrets.randbelow(10)) for _ in range(8))
    now = utc_now()
    expires = (now + timedelta(minutes=PASSWORD_RESET_TTL_MINUTES)).isoformat()

    async with get_db() as db:
        user_row = await (await db.execute("SELECT id FROM users WHERE email = ?", (username,))).fetchone()
        if user_row is not None:
            await db.execute(
                "UPDATE password_resets SET used = 1 WHERE user_id = ? AND used = 0",
                (int(user_row["id"]),),
            )
            await db.execute(
                """
                INSERT INTO password_resets (user_id, token_hash, expires_at, used, created_at)
                VALUES (?, ?, ?, 0, ?)
                """,
                (int(user_row["id"]), hash_token(raw_code), expires, now.isoformat()),
            )
            await db.commit()

    payload: dict[str, object] = {
        "message": "If the account exists, a password reset code has been generated.",
        "expires_in_minutes": PASSWORD_RESET_TTL_MINUTES,
    }
    if EXPOSE_LOCAL_RESET_TOKEN and user_row is not None:
        payload["local_reset_token"] = raw_code
    return payload


@router.post("/password-reset/confirm")
async def confirm_password_reset(body: PasswordResetConfirmRequest) -> dict[str, str]:
    """Reset password using reset code while preserving encrypted notes."""
    raw_identifier = body.username or body.email or ""
    try:
        username = normalize_username(raw_identifier)
        validate_password_strength(body.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    token_digest = hash_token(body.reset_token.strip())
    now = utc_now()

    async with get_db() as db:
        user_row = await (await db.execute("SELECT * FROM users WHERE email = ?", (username,))).fetchone()
        if user_row is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset details.")

        user_id = int(user_row["id"])
        reset_row = await (
            await db.execute(
                """
                SELECT id, expires_at
                FROM password_resets
                WHERE user_id = ? AND token_hash = ? AND used = 0
                ORDER BY id DESC LIMIT 1
                """,
                (user_id, token_digest),
            )
        ).fetchone()

        if reset_row is None or datetime.fromisoformat(str(reset_row["expires_at"])) < now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reset code is invalid or expired.",
            )

        try:
            dek = unwrap_session_dek(str(user_row["wrapped_dek_recovery"]))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to re-wrap user encryption key.",
            ) from exc

        new_pw_hash = hash_secret(body.new_password)
        new_wrapped_pw = wrap_dek(dek, body.new_password)

        await db.execute(
            """
            UPDATE users
            SET password_hash = ?, wrapped_dek_pw = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_pw_hash, new_wrapped_pw, now.isoformat(), user_id),
        )
        await db.execute("UPDATE password_resets SET used = 1 WHERE id = ?", (int(reset_row["id"]),))
        await db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        await db.commit()

    return {"message": "Password reset successfully. Sign in with your new password."}
