"""Authentication, role-based access control, ownership, and audit decorators."""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import Any

from fastapi import HTTPException, status

from intrasocial.core.database import get_db
from intrasocial.models.domain import User, UserRole, utc_now_iso


def _extract_user(args: tuple[Any, ...], kwargs: dict[str, Any]) -> User | None:
    user = kwargs.get("current_user")
    if isinstance(user, User):
        return user
    for arg in args:
        if isinstance(arg, User):
            return arg
    return None


def _raise_denied(message: str, http_status: int) -> None:
    raise HTTPException(status_code=http_status, detail=message)


def require_auth(func: Callable[..., Any]) -> Callable[..., Any]:
    """Ensure the caller passes an active, authenticated User."""

    @functools.wraps(func)
    async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
        user = _extract_user(args, kwargs)
        if user is None or not user.is_active:
            _raise_denied("Authentication required.", status.HTTP_401_UNAUTHORIZED)
        return await func(*args, **kwargs)

    @functools.wraps(func)
    def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
        user = _extract_user(args, kwargs)
        if user is None or not user.is_active:
            raise PermissionError("Authentication required.")
        return func(*args, **kwargs)

    return async_wrapper if inspect.iscoroutinefunction(func) else sync_wrapper


def require_role(*allowed_roles: UserRole | str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Restrict access to users whose role matches one of allowed_roles."""
    normalized = {
        r.value if isinstance(r, UserRole) else str(r).lower() for r in allowed_roles
    }

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            user = _extract_user(args, kwargs)
            if user is None or not user.is_active:
                _raise_denied("Authentication required.", status.HTTP_401_UNAUTHORIZED)
            if user.role.value not in normalized:
                _raise_denied(
                    "Insufficient permissions for this action.",
                    status.HTTP_403_FORBIDDEN,
                )
            return await func(*args, **kwargs)

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            user = _extract_user(args, kwargs)
            if user is None or not user.is_active:
                raise PermissionError("Authentication required.")
            if user.role.value not in normalized:
                raise PermissionError("Insufficient permissions for this action.")
            return func(*args, **kwargs)

        return async_wrapper if inspect.iscoroutinefunction(func) else sync_wrapper

    return decorator


def require_owner(
    owner_id_param: str = "owner_id",
    allow_moderator: bool = True,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Verify the authenticated user owns the target resource (or can moderate)."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            user = _extract_user(args, kwargs)
            if user is None or not user.is_active:
                _raise_denied("Authentication required.", status.HTTP_401_UNAUTHORIZED)
            owner_id = kwargs.get(owner_id_param)
            if owner_id is not None:
                is_owner = int(owner_id) == user.id
                if not is_owner and not (allow_moderator and user.can_moderate()):
                    _raise_denied(
                        "Only the resource owner or a moderator can perform this action.",
                        status.HTTP_403_FORBIDDEN,
                    )
            return await func(*args, **kwargs)

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            user = _extract_user(args, kwargs)
            if user is None or not user.is_active:
                raise PermissionError("Authentication required.")
            owner_id = kwargs.get(owner_id_param)
            if owner_id is not None:
                is_owner = int(owner_id) == user.id
                if not is_owner and not (allow_moderator and user.can_moderate()):
                    raise PermissionError(
                        "Only the resource owner or a moderator can perform this action."
                    )
            return func(*args, **kwargs)

        return async_wrapper if inspect.iscoroutinefunction(func) else sync_wrapper

    return decorator


def audit_log(action_name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Record security and administrative events into the audit_logs table."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            result = await func(*args, **kwargs)
            user = _extract_user(args, kwargs)
            try:
                async with get_db() as db:
                    await db.execute(
                        """
                        INSERT INTO audit_logs (user_id, username, action, detail, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            user.id if user else None,
                            user.username if user else "system",
                            action_name,
                            f"function={func.__name__}",
                            utc_now_iso(),
                        ),
                    )
                    await db.commit()
            except Exception:
                # Audit logging must never break primary request execution.
                pass
            return result

        return async_wrapper

    return decorator
