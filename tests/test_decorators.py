"""Tests for authentication, RBAC, and ownership decorators."""

import pytest

from intrasocial.core.decorators import require_auth, require_owner, require_role
from intrasocial.models.domain import User, UserRole


@require_auth
def protected_sync(*, current_user: User | None = None) -> str:
    assert current_user is not None
    return f"ok:{current_user.username}"


@require_role(UserRole.ADMIN)
def admin_only_sync(*, current_user: User | None = None) -> str:
    return "admin-ok"


@require_owner(owner_id_param="owner_id", allow_moderator=True)
def owner_only_sync(*, owner_id: int, current_user: User | None = None) -> str:
    return f"deleted:{owner_id}"


def test_sync_decorators() -> None:
    member = User(id=2, username="member1", display_name="Member One", role=UserRole.MEMBER)
    mod = User(id=3, username="mod1", display_name="Mod One", role=UserRole.MODERATOR)
    admin = User(id=1, username="admin1", display_name="Admin One", role=UserRole.ADMIN)

    with pytest.raises(PermissionError):
        protected_sync(current_user=None)
    assert protected_sync(current_user=member) == "ok:member1"

    with pytest.raises(PermissionError):
        admin_only_sync(current_user=member)
    assert admin_only_sync(current_user=admin) == "admin-ok"

    with pytest.raises(PermissionError):
        owner_only_sync(owner_id=99, current_user=member)
    assert owner_only_sync(owner_id=2, current_user=member) == "deleted:2"
    assert owner_only_sync(owner_id=99, current_user=mod) == "deleted:99"
