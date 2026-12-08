"""REST API routes for generator-backed feed loading, posts, likes, and comments."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from intrasocial.api.deps import get_current_user
from intrasocial.config import FEED_PAGE_SIZE, MAX_COMMENT_LENGTH, MAX_POST_LENGTH
from intrasocial.core.database import get_db
from intrasocial.core.decorators import audit_log, require_auth, require_owner
from intrasocial.models.domain import Comment, Post, User, VALID_CATEGORIES, utc_now_iso
from intrasocial.services.feed_generator import async_feed_stream
from intrasocial.services.integrations import dispatch_webhooks

router = APIRouter(prefix="/posts", tags=["Posts & Feed"])


class CreatePostRequest(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_POST_LENGTH)
    category: str = Field(default="General")


class CreateCommentRequest(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_COMMENT_LENGTH)


@require_owner(owner_id_param="owner_id", allow_moderator=True)
async def _authorize_post_deletion(*, current_user: User, owner_id: int) -> None:
    """Enforce owner or moderator authorization via decorator."""
    return None


@router.get("")
@require_auth
async def get_feed(
    cursor_id: int | None = Query(default=None),
    limit: int = Query(default=FEED_PAGE_SIZE, ge=1, le=50),
    category: str | None = Query(default=None),
    search: str = Query(default=""),
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Load a paginated feed batch using the lazy async_feed_stream generator."""
    stream = async_feed_stream(
        viewer_id=current_user.id,
        category=category,
        search_query=search,
        batch_size=limit + 1,
        cursor_id=cursor_id,
    )
    first_batch: list[Post] = []
    async for batch in stream:
        first_batch = batch
        break

    has_more = len(first_batch) > limit
    items = first_batch[:limit]
    next_cursor = items[-1].id if has_more and items else None
    return {
        "items": [post.to_dict() for post in items],
        "next_cursor": next_cursor,
        "has_more": has_more,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
@require_auth
@audit_log("post.created")
async def create_post(
    body: CreatePostRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Create a new internal post and trigger configured LAN webhooks."""
    if body.category not in VALID_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Category must be one of {VALID_CATEGORIES}.",
        )
    try:
        draft = Post(
            id=0,
            author_id=current_user.id,
            content=body.content,
            category=body.category,
            author_username=current_user.username,
            author_display_name=current_user.display_name,
            author_department=current_user.department,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    now = utc_now_iso()
    async with get_db() as db:
        cursor = await db.execute(
            """
            INSERT INTO posts (author_id, category, content, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (current_user.id, draft.category, draft.content, now, now),
        )
        post_id = int(cursor.lastrowid)
        await db.commit()

    draft.id = post_id
    draft.created_at = now
    draft.updated_at = now
    post_dict = draft.to_dict()

    asyncio.create_task(dispatch_webhooks("post.created", post_dict))
    return post_dict


@router.post("/{post_id}/like")
@require_auth
async def toggle_post_like(
    post_id: int,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Toggle reaction/acknowledgment on a post."""
    async with get_db() as db:
        post_row = await (await db.execute("SELECT id FROM posts WHERE id = ?", (post_id,))).fetchone()
        if post_row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")

        existing = await (
            await db.execute(
                "SELECT 1 FROM post_likes WHERE post_id = ? AND user_id = ?",
                (post_id, current_user.id),
            )
        ).fetchone()
        if existing:
            await db.execute(
                "DELETE FROM post_likes WHERE post_id = ? AND user_id = ?",
                (post_id, current_user.id),
            )
            liked = False
        else:
            await db.execute(
                "INSERT INTO post_likes (post_id, user_id, created_at) VALUES (?, ?, ?)",
                (post_id, current_user.id, utc_now_iso()),
            )
            liked = True
        await db.commit()

        count_row = await (
            await db.execute("SELECT COUNT(*) AS cnt FROM post_likes WHERE post_id = ?", (post_id,))
        ).fetchone()

    return {"post_id": post_id, "liked_by_me": liked, "like_count": int(count_row["cnt"])}


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
@require_auth
@audit_log("post.deleted")
async def delete_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete a post if the caller is its author or an admin/moderator."""
    async with get_db() as db:
        row = await (
            await db.execute("SELECT author_id FROM posts WHERE id = ?", (post_id,))
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")

        await _authorize_post_deletion(
            current_user=current_user, owner_id=int(row["author_id"])
        )
        await db.execute("DELETE FROM posts WHERE id = ?", (post_id,))
        await db.commit()


@router.post("/{post_id}/comments", status_code=status.HTTP_201_CREATED)
@require_auth
async def add_comment(
    post_id: int,
    body: CreateCommentRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Attach a comment to an existing post."""
    try:
        draft = Comment(
            id=0,
            post_id=post_id,
            author_id=current_user.id,
            content=body.content,
            author_username=current_user.username,
            author_display_name=current_user.display_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    now = utc_now_iso()
    async with get_db() as db:
        post_row = await (await db.execute("SELECT id FROM posts WHERE id = ?", (post_id,))).fetchone()
        if post_row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")

        cursor = await db.execute(
            """
            INSERT INTO comments (post_id, author_id, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (post_id, current_user.id, draft.content, now),
        )
        draft.id = int(cursor.lastrowid)
        draft.created_at = now
        await db.commit()

    return draft.to_dict()
