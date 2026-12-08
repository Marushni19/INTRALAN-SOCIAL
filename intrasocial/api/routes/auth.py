"""Authentication, user profile, directory, and E2EE key distribution routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from intrasocial.api.deps import get_current_user
from intrasocial.core.crypto import create_access_token, hash_password, verify_password
from intrasocial.core.database import get_db
from intrasocial.core.decorators import audit_log, require_auth
from intrasocial.models.domain import User, UserRole, utc_now_iso

router = APIRouter(tags=["Authentication & Users"])


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    display_name: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    department: str = Field(default="General", max_length=48)
    public_key: str = Field(min_length=16)
    encrypted_private_key: str = Field(min_length=16)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=64)
    department: str | None = Field(default=None, max_length=48)
    bio: str | None = Field(default=None, max_length=300)


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
async def register_user(body: RegisterRequest) -> dict[str, object]:
    """Register a new internal user and store their encrypted X25519 key bundle."""
    username = body.username.strip().lower()
    if not username.replace("_", "").replace(".", "").isalnum():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username may only contain letters, numbers, underscores, and dots.",
        )

    try:
        pw_hash = hash_password(body.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    now = utc_now_iso()
    async with get_db() as db:
        existing = await (
            await db.execute("SELECT id FROM users WHERE username = ?", (username,))
        ).fetchone()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username is already registered.",
            )

        count_row = await (await db.execute("SELECT COUNT(*) AS cnt FROM users")).fetchone()
        assigned_role = UserRole.ADMIN.value if int(count_row["cnt"]) == 0 else UserRole.MEMBER.value

        cursor = await db.execute(
            """
            INSERT INTO users (
                username, display_name, department, bio, role,
                password_hash, public_key, encrypted_private_key, is_active, created_at
            )
            VALUES (?, ?, ?, '', ?, ?, ?, ?, 1, ?)
            """,
            (
                username,
                body.display_name.strip(),
                body.department.strip() or "General",
                assigned_role,
                pw_hash,
                body.public_key,
                body.encrypted_private_key,
                now,
            ),
        )
        user_id = cursor.lastrowid
        await db.execute(
            """
            INSERT INTO audit_logs (user_id, username, action, detail, created_at)
            VALUES (?, ?, 'user.registered', ?, ?)
            """,
            (user_id, username, f"role={assigned_role}", now),
        )
        await db.commit()
        row = await (await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))).fetchone()

    user = User.from_row(row)
    token = create_access_token(user.id, user.username, user.role.value)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user.to_dict(),
        "encrypted_private_key": str(row["encrypted_private_key"]),
    }


@router.post("/auth/login")
async def login_user(body: LoginRequest) -> dict[str, object]:
    """Authenticate an existing user and return JWT plus their encrypted private key."""
    username = body.username.strip().lower()
    async with get_db() as db:
        row = await (
            await db.execute("SELECT * FROM users WHERE username = ?", (username,))
        ).fetchone()
        if row is None or not verify_password(body.password, str(row["password_hash"])):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password.",
            )
        if not bool(row["is_active"]):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is deactivated.",
            )
        await db.execute(
            """
            INSERT INTO audit_logs (user_id, username, action, detail, created_at)
            VALUES (?, ?, 'user.login', 'session_issued', ?)
            """,
            (int(row["id"]), username, utc_now_iso()),
        )
        await db.commit()

    user = User.from_row(row)
    token = create_access_token(user.id, user.username, user.role.value)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user.to_dict(),
        "encrypted_private_key": str(row["encrypted_private_key"]),
    }


@router.get("/users/me")
@require_auth
async def get_my_profile(current_user: User = Depends(get_current_user)) -> dict[str, object]:
    """Return the authenticated user's profile."""
    return current_user.to_dict()


@router.patch("/users/me")
@require_auth
@audit_log("profile.updated")
async def update_my_profile(
    body: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Update the authenticated user's display name, department, or bio."""
    try:
        current_user.update_profile(
            display_name=body.display_name,
            department=body.department,
            bio=body.bio,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    async with get_db() as db:
        await db.execute(
            """
            UPDATE users
            SET display_name = ?, department = ?, bio = ?
            WHERE id = ?
            """,
            (current_user.display_name, current_user.department, current_user.bio, current_user.id),
        )
        await db.commit()
    return current_user.to_dict()


@router.get("/users")
@require_auth
async def list_users(current_user: User = Depends(get_current_user)) -> list[dict[str, object]]:
    """List active internal directory members."""
    async with get_db() as db:
        cursor = await db.execute(
            "SELECT * FROM users WHERE is_active = 1 ORDER BY display_name ASC"
        )
        rows = await cursor.fetchall()
    return [User.from_row(row).to_dict() for row in rows]


@router.get("/keys/{user_id}")
@require_auth
async def get_user_public_key(
    user_id: int,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Fetch a peer's X25519 public key and fingerprint for E2EE messaging."""
    async with get_db() as db:
        row = await (await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    peer = User.from_row(row)
    return {
        "user_id": peer.id,
        "username": peer.username,
        "public_key": peer.public_key,
        "key_fingerprint": peer.fingerprint(),
    }
