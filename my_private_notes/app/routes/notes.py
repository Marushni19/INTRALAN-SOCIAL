"""Encrypted personal notes CRUD, search, categories, tags, favorites, and archive routes."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.database import get_db
from app.deps import AuthenticatedContext, get_current_context
from app.security import (
    decrypt_text,
    encrypt_text,
    html_to_plain_text,
    sanitize_rich_html,
    utc_now_iso,
)

router = APIRouter(prefix="/api/notes", tags=["Notes"])


class NoteCreateRequest(BaseModel):
    title: str = Field(default="Untitled Note", max_length=200)
    content_html: str = Field(default="", max_length=100_000)
    category: str = Field(default="Personal", min_length=1, max_length=40)
    tags: list[str] = Field(default_factory=list, max_length=20)
    is_favorite: bool = False


class NoteUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    content_html: str | None = Field(default=None, max_length=100_000)
    category: str | None = Field(default=None, min_length=1, max_length=40)
    tags: list[str] | None = Field(default=None, max_length=20)
    is_favorite: bool | None = None
    is_archived: bool | None = None


def _clean_tags(raw_tags: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in raw_tags:
        tag = item.strip().lstrip("#")[:30]
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            result.append(tag)
    return result


def _decrypt_note_row(row: Any, ctx: AuthenticatedContext) -> dict[str, object]:
    title = decrypt_text(
        str(row["encrypted_title"]), str(row["title_nonce"]), ctx.dek, ctx.user_id
    )
    content_html = decrypt_text(
        str(row["encrypted_content"]), str(row["content_nonce"]), ctx.dek, ctx.user_id
    )
    plain = html_to_plain_text(content_html)
    snippet = plain[:140] + ("..." if len(plain) > 140 else "")
    tags = json.loads(str(row["tags_json"]))
    return {
        "id": int(row["id"]),
        "title": title,
        "content_html": content_html,
        "plain_text": plain,
        "snippet": snippet,
        "category": str(row["category"]),
        "tags": tags,
        "is_favorite": bool(row["is_favorite"]),
        "is_archived": bool(row["is_archived"]),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


@router.get("/meta/facets")
async def get_note_facets(
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> dict[str, object]:
    """Return note counts, categories, and tags for sidebar navigation."""
    async with get_db() as db:
        rows = await (
            await db.execute(
                """
                SELECT category, tags_json, is_favorite, is_archived
                FROM notes
                WHERE user_id = ?
                """,
                (ctx.user_id,),
            )
        ).fetchall()

    active_count = 0
    favorite_count = 0
    archived_count = 0
    categories: Counter[str] = Counter()
    tags: Counter[str] = Counter()

    for row in rows:
        archived = bool(row["is_archived"])
        if archived:
            archived_count += 1
        else:
            active_count += 1
            if bool(row["is_favorite"]):
                favorite_count += 1
            categories[str(row["category"])] += 1
            for t in json.loads(str(row["tags_json"])):
                tags[str(t)] += 1

    return {
        "counts": {
            "all": active_count,
            "favorites": favorite_count,
            "archived": archived_count,
        },
        "categories": [
            {"name": k, "count": v} for k, v in sorted(categories.items(), key=lambda x: x[0].lower())
        ],
        "tags": [
            {"name": k, "count": v} for k, v in sorted(tags.items(), key=lambda x: (-x[1], x[0].lower()))
        ],
    }


@router.get("")
async def list_notes(
    view: str = Query(default="all", pattern="^(all|recent|favorites|archived)$"),
    category: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    q: str = Query(default=""),
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> list[dict[str, object]]:
    """Decrypt and return the authenticated user's notes filtered by view, facet, and search."""
    clauses = ["user_id = ?"]
    params: list[object] = [ctx.user_id]

    if view == "archived":
        clauses.append("is_archived = 1")
    else:
        clauses.append("is_archived = 0")
        if view == "favorites":
            clauses.append("is_favorite = 1")

    if category:
        clauses.append("category = ?")
        params.append(category.strip())

    where_sql = " AND ".join(clauses)
    limit_sql = "LIMIT 12" if view == "recent" else ""

    async with get_db() as db:
        rows = await (
            await db.execute(
                f"""
                SELECT * FROM notes
                WHERE {where_sql}
                ORDER BY is_favorite DESC, updated_at DESC, id DESC
                {limit_sql}
                """,
                params,
            )
        ).fetchall()

    if view == "recent":
        rows = sorted(rows, key=lambda r: (str(r["updated_at"]), int(r["id"])), reverse=True)

    needle = q.strip().lower()
    tag_filter = tag.strip().lower() if tag else None
    notes: list[dict[str, object]] = []

    for row in rows:
        note = _decrypt_note_row(row, ctx)
        if tag_filter:
            note_tags_lower = {str(t).lower() for t in note["tags"]}  # type: ignore[union-attr]
            if tag_filter not in note_tags_lower:
                continue
        if needle:
            haystack = (
                f"{note['title']} {note['plain_text']} {note['category']} "
                f"{' '.join(note['tags'])}"  # type: ignore[arg-type]
            ).lower()
            if needle not in haystack:
                continue
        notes.append(note)

    return notes


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_note(
    body: NoteCreateRequest,
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> dict[str, object]:
    """Sanitize and encrypt a new note with the user's DEK before storing."""
    title = body.title.strip() or "Untitled Note"
    safe_html = sanitize_rich_html(body.content_html)
    category = body.category.strip() or "Personal"
    tags = _clean_tags(body.tags)

    enc_title, title_nonce = encrypt_text(title, ctx.dek, ctx.user_id)
    enc_content, content_nonce = encrypt_text(safe_html, ctx.dek, ctx.user_id)
    now = utc_now_iso()

    async with get_db() as db:
        cursor = await db.execute(
            """
            INSERT INTO notes (
                user_id, encrypted_title, title_nonce,
                encrypted_content, content_nonce, category,
                tags_json, is_favorite, is_archived, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                ctx.user_id,
                enc_title,
                title_nonce,
                enc_content,
                content_nonce,
                category,
                json.dumps(tags),
                1 if body.is_favorite else 0,
                now,
                now,
            ),
        )
        note_id = int(cursor.lastrowid)
        await db.commit()
        row = await (
            await db.execute(
                "SELECT * FROM notes WHERE id = ? AND user_id = ?", (note_id, ctx.user_id)
            )
        ).fetchone()

    return _decrypt_note_row(row, ctx)


@router.get("/{note_id}")
async def get_note(
    note_id: int,
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> dict[str, object]:
    """Fetch and decrypt a single note owned by the authenticated user."""
    async with get_db() as db:
        row = await (
            await db.execute(
                "SELECT * FROM notes WHERE id = ? AND user_id = ?", (note_id, ctx.user_id)
            )
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")
    return _decrypt_note_row(row, ctx)


@router.put("/{note_id}")
async def update_note(
    note_id: int,
    body: NoteUpdateRequest,
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> dict[str, object]:
    """Update and re-encrypt a note owned by the authenticated user."""
    async with get_db() as db:
        row = await (
            await db.execute(
                "SELECT * FROM notes WHERE id = ? AND user_id = ?", (note_id, ctx.user_id)
            )
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")

        existing = _decrypt_note_row(row, ctx)
        new_title = (
            (body.title.strip() or "Untitled Note")
            if body.title is not None
            else str(existing["title"])
        )
        new_html = (
            sanitize_rich_html(body.content_html)
            if body.content_html is not None
            else str(existing["content_html"])
        )
        new_category = (
            (body.category.strip() or "Personal")
            if body.category is not None
            else str(existing["category"])
        )
        new_tags = (
            _clean_tags(body.tags) if body.tags is not None else list(existing["tags"])  # type: ignore[arg-type]
        )
        new_fav = (
            body.is_favorite if body.is_favorite is not None else bool(existing["is_favorite"])
        )
        new_arch = (
            body.is_archived if body.is_archived is not None else bool(existing["is_archived"])
        )

        enc_title, title_nonce = encrypt_text(new_title, ctx.dek, ctx.user_id)
        enc_content, content_nonce = encrypt_text(new_html, ctx.dek, ctx.user_id)
        now = utc_now_iso()

        await db.execute(
            """
            UPDATE notes
            SET encrypted_title = ?, title_nonce = ?,
                encrypted_content = ?, content_nonce = ?,
                category = ?, tags_json = ?,
                is_favorite = ?, is_archived = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                enc_title,
                title_nonce,
                enc_content,
                content_nonce,
                new_category,
                json.dumps(new_tags),
                1 if new_fav else 0,
                1 if new_arch else 0,
                now,
                note_id,
                ctx.user_id,
            ),
        )
        await db.commit()
        updated_row = await (
            await db.execute(
                "SELECT * FROM notes WHERE id = ? AND user_id = ?", (note_id, ctx.user_id)
            )
        ).fetchone()

    return _decrypt_note_row(updated_row, ctx)


@router.patch("/{note_id}/favorite")
async def toggle_favorite(
    note_id: int,
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> dict[str, object]:
    """Toggle favorite state on a note owned by the authenticated user."""
    async with get_db() as db:
        row = await (
            await db.execute(
                "SELECT is_favorite FROM notes WHERE id = ? AND user_id = ?",
                (note_id, ctx.user_id),
            )
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")

        next_val = 0 if bool(row["is_favorite"]) else 1
        await db.execute(
            "UPDATE notes SET is_favorite = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (next_val, utc_now_iso(), note_id, ctx.user_id),
        )
        await db.commit()
        updated = await (
            await db.execute(
                "SELECT * FROM notes WHERE id = ? AND user_id = ?", (note_id, ctx.user_id)
            )
        ).fetchone()
    return _decrypt_note_row(updated, ctx)


@router.patch("/{note_id}/archive")
async def toggle_archive(
    note_id: int,
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> dict[str, object]:
    """Toggle archive state on a note owned by the authenticated user."""
    async with get_db() as db:
        row = await (
            await db.execute(
                "SELECT is_archived FROM notes WHERE id = ? AND user_id = ?",
                (note_id, ctx.user_id),
            )
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")

        next_val = 0 if bool(row["is_archived"]) else 1
        await db.execute(
            "UPDATE notes SET is_archived = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (next_val, utc_now_iso(), note_id, ctx.user_id),
        )
        await db.commit()
        updated = await (
            await db.execute(
                "SELECT * FROM notes WHERE id = ? AND user_id = ?", (note_id, ctx.user_id)
            )
        ).fetchone()
    return _decrypt_note_row(updated, ctx)


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(
    note_id: int,
    ctx: AuthenticatedContext = Depends(get_current_context),
) -> None:
    """Permanently delete a note owned by the authenticated user."""
    async with get_db() as db:
        cursor = await db.execute(
            "DELETE FROM notes WHERE id = ? AND user_id = ?", (note_id, ctx.user_id)
        )
        await db.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found.")
