"""Object-oriented domain classes: User, Post, Comment, and Message."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping

from intrasocial.config import MAX_COMMENT_LENGTH, MAX_MESSAGE_LENGTH, MAX_POST_LENGTH
from intrasocial.core.crypto import decrypt_message, encrypt_message, public_key_fingerprint

VALID_CATEGORIES = ("General", "Announcement", "Engineering", "Operations")


class UserRole(str, Enum):
    """Access-control roles within IntraSocial."""

    ADMIN = "admin"
    MODERATOR = "moderator"
    MEMBER = "member"


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


@dataclass
class User:
    """Represents an internal organization member."""

    id: int
    username: str
    display_name: str
    department: str = "General"
    bio: str = ""
    role: UserRole = UserRole.MEMBER
    public_key: str = ""
    is_active: bool = True
    created_at: str = field(default_factory=utc_now_iso)

    def __post_init__(self) -> None:
        self.username = self.username.strip().lower()
        self.display_name = self.display_name.strip()
        self.department = self.department.strip() or "General"
        self.bio = self.bio.strip()
        if isinstance(self.role, str):
            self.role = UserRole(self.role.lower())
        if not self.username or len(self.username) < 3:
            raise ValueError("Username must be at least 3 characters.")
        if not self.display_name:
            raise ValueError("Display name cannot be empty.")

    def is_admin(self) -> bool:
        """Return True if the user holds the administrator role."""
        return self.role == UserRole.ADMIN

    def can_moderate(self) -> bool:
        """Return True if the user can moderate content or manage integrations."""
        return self.role in (UserRole.ADMIN, UserRole.MODERATOR)

    def fingerprint(self) -> str:
        """Return a human-verifiable SHA-256 fingerprint of the user's X25519 key."""
        if not self.public_key:
            return "UNAVAILABLE"
        return public_key_fingerprint(self.public_key)

    def update_profile(
        self,
        display_name: str | None = None,
        department: str | None = None,
        bio: str | None = None,
    ) -> None:
        """Update mutable profile attributes with validation."""
        if display_name is not None:
            cleaned = display_name.strip()
            if not cleaned:
                raise ValueError("Display name cannot be empty.")
            self.display_name = cleaned
        if department is not None:
            self.department = department.strip() or "General"
        if bio is not None:
            self.bio = bio.strip()[:300]

    def to_dict(self) -> dict[str, Any]:
        """Serialize public user attributes for REST responses."""
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "department": self.department,
            "bio": self.bio,
            "role": self.role.value,
            "public_key": self.public_key,
            "key_fingerprint": self.fingerprint(),
            "is_active": self.is_active,
            "created_at": self.created_at,
        }

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> User:
        """Construct a User instance from a database row."""
        return cls(
            id=int(row["id"]),
            username=str(row["username"]),
            display_name=str(row["display_name"]),
            department=str(row["department"]),
            bio=str(row["bio"]),
            role=UserRole(str(row["role"])),
            public_key=str(row["public_key"]),
            is_active=bool(row["is_active"]),
            created_at=str(row["created_at"]),
        )


@dataclass
class Comment:
    """Represents a reply attached to a Post."""

    id: int
    post_id: int
    author_id: int
    content: str
    author_username: str = ""
    author_display_name: str = ""
    created_at: str = field(default_factory=utc_now_iso)

    def __post_init__(self) -> None:
        self.content = self.content.strip()
        if not self.content:
            raise ValueError("Comment content cannot be empty.")
        if len(self.content) > MAX_COMMENT_LENGTH:
            raise ValueError(f"Comment exceeds {MAX_COMMENT_LENGTH} characters.")

    def to_dict(self) -> dict[str, Any]:
        """Serialize comment fields for JSON output."""
        return {
            "id": self.id,
            "post_id": self.post_id,
            "author_id": self.author_id,
            "author_username": self.author_username,
            "author_display_name": self.author_display_name,
            "content": self.content,
            "created_at": self.created_at,
        }

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Comment:
        """Construct a Comment instance from a database row."""
        return cls(
            id=int(row["id"]),
            post_id=int(row["post_id"]),
            author_id=int(row["author_id"]),
            content=str(row["content"]),
            author_username=str(row["author_username"]) if "author_username" in row.keys() else "",
            author_display_name=(
                str(row["author_display_name"]) if "author_display_name" in row.keys() else ""
            ),
            created_at=str(row["created_at"]),
        )


@dataclass
class Post:
    """Represents an internal feed post authored by a User."""

    id: int
    author_id: int
    content: str
    category: str = "General"
    author_username: str = ""
    author_display_name: str = ""
    author_department: str = ""
    like_count: int = 0
    liked_by_me: bool = False
    comment_count: int = 0
    comments: list[Comment] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def __post_init__(self) -> None:
        self.content = self.content.strip()
        if not self.content:
            raise ValueError("Post content cannot be empty.")
        if len(self.content) > MAX_POST_LENGTH:
            raise ValueError(f"Post exceeds {MAX_POST_LENGTH} characters.")
        if self.category not in VALID_CATEGORIES:
            raise ValueError(f"Category must be one of {VALID_CATEGORIES}.")

    def edit_content(self, new_content: str, new_category: str | None = None) -> None:
        """Validate and update post text and optional category."""
        cleaned = new_content.strip()
        if not cleaned:
            raise ValueError("Post content cannot be empty.")
        if len(cleaned) > MAX_POST_LENGTH:
            raise ValueError(f"Post exceeds {MAX_POST_LENGTH} characters.")
        if new_category is not None:
            if new_category not in VALID_CATEGORIES:
                raise ValueError(f"Category must be one of {VALID_CATEGORIES}.")
            self.category = new_category
        self.content = cleaned
        self.updated_at = utc_now_iso()

    def add_comment(self, comment: Comment) -> None:
        """Attach a validated Comment to this post."""
        if comment.post_id != self.id:
            raise ValueError("Comment post_id does not match Post id.")
        self.comments.append(comment)
        self.comment_count = len(self.comments)

    def to_dict(self) -> dict[str, Any]:
        """Serialize post data including embedded comments."""
        return {
            "id": self.id,
            "author_id": self.author_id,
            "author_username": self.author_username,
            "author_display_name": self.author_display_name,
            "author_department": self.author_department,
            "category": self.category,
            "content": self.content,
            "like_count": self.like_count,
            "liked_by_me": self.liked_by_me,
            "comment_count": self.comment_count,
            "comments": [c.to_dict() for c in self.comments],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Post:
        """Construct a Post instance from a joined database row."""
        keys = set(row.keys())
        return cls(
            id=int(row["id"]),
            author_id=int(row["author_id"]),
            content=str(row["content"]),
            category=str(row["category"]),
            author_username=str(row["author_username"]) if "author_username" in keys else "",
            author_display_name=(
                str(row["author_display_name"]) if "author_display_name" in keys else ""
            ),
            author_department=str(row["author_department"]) if "author_department" in keys else "",
            like_count=int(row["like_count"]) if "like_count" in keys else 0,
            liked_by_me=bool(row["liked_by_me"]) if "liked_by_me" in keys else False,
            comment_count=int(row["comment_count"]) if "comment_count" in keys else 0,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )


@dataclass
class Message:
    """Represents an end-to-end encrypted direct message between two Users."""

    id: int
    sender_id: int
    recipient_id: int
    ciphertext: str
    nonce: str
    sender_pub_key: str
    key_version: int = 1
    created_at: str = field(default_factory=utc_now_iso)
    plaintext: str | None = field(default=None, repr=False)

    @classmethod
    def create_encrypted(
        cls,
        sender_id: int,
        recipient_id: int,
        plaintext: str,
        sender_private_bytes: bytes,
        sender_public_b64: str,
        recipient_public_b64: str,
        key_version: int = 1,
    ) -> Message:
        """Create a Message with AES-256-GCM ciphertext derived via X25519 ECDH."""
        cleaned = plaintext.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        if len(cleaned) > MAX_MESSAGE_LENGTH:
            raise ValueError(f"Message exceeds {MAX_MESSAGE_LENGTH} characters.")
        if sender_id == recipient_id:
            raise ValueError("Cannot send a direct message to yourself.")

        ciphertext, nonce = encrypt_message(
            plaintext=cleaned,
            my_private_bytes=sender_private_bytes,
            peer_public_b64=recipient_public_b64,
            sender_id=sender_id,
            recipient_id=recipient_id,
            key_version=key_version,
        )
        return cls(
            id=0,
            sender_id=sender_id,
            recipient_id=recipient_id,
            ciphertext=ciphertext,
            nonce=nonce,
            sender_pub_key=sender_public_b64,
            key_version=key_version,
            plaintext=cleaned,
        )

    def decrypt_with_key(self, my_private_bytes: bytes, peer_public_b64: str) -> str:
        """Decrypt this message locally in the client session."""
        text = decrypt_message(
            ciphertext_b64=self.ciphertext,
            nonce_b64=self.nonce,
            my_private_bytes=my_private_bytes,
            peer_public_b64=peer_public_b64,
            sender_id=self.sender_id,
            recipient_id=self.recipient_id,
            key_version=self.key_version,
        )
        self.plaintext = text
        return text

    def to_dict(self) -> dict[str, Any]:
        """Serialize encrypted wire fields (plaintext is intentionally excluded)."""
        return {
            "id": self.id,
            "sender_id": self.sender_id,
            "recipient_id": self.recipient_id,
            "ciphertext": self.ciphertext,
            "nonce": self.nonce,
            "sender_pub_key": self.sender_pub_key,
            "key_version": self.key_version,
            "created_at": self.created_at,
        }

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Message:
        """Construct an encrypted Message instance from a database row."""
        return cls(
            id=int(row["id"]),
            sender_id=int(row["sender_id"]),
            recipient_id=int(row["recipient_id"]),
            ciphertext=str(row["ciphertext"]),
            nonce=str(row["nonce"]),
            sender_pub_key=str(row["sender_pub_key"]),
            key_version=int(row["key_version"]),
            created_at=str(row["created_at"]),
        )
