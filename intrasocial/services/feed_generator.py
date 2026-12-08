"""Generator-based lazy feed loading and incremental filtering."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable, Iterator
from pathlib import Path

from intrasocial.core.database import get_db
from intrasocial.models.domain import Comment, Post


def feed_batch_generator(posts: Iterable[Post], batch_size: int = 10) -> Iterator[list[Post]]:
    """Lazily yield fixed-size batches of Post objects from any iterable."""
    if batch_size <= 0:
        raise ValueError("batch_size must be positive.")
    batch: list[Post] = []
    for post in posts:
        batch.append(post)
        if len(batch) >= batch_size:
            yield batch
            batch = []
    if batch:
        yield batch


def search_posts_generator(
    posts: Iterable[Post],
    query: str = "",
    category: str | None = None,
) -> Iterator[Post]:
    """Lazily yield posts matching text query and optional category."""
    needle = query.strip().lower()
    for post in posts:
        if category and category != "All" and post.category != category:
            continue
        if needle:
            haystack = (
                f"{post.content} {post.author_display_name} "
                f"{post.author_username} {post.author_department}"
            ).lower()
            if needle not in haystack:
                continue
        yield post


async def async_feed_stream(
    viewer_id: int,
    category: str | None = None,
    search_query: str = "",
    batch_size: int = 10,
    cursor_id: int | None = None,
    db_path: Path | None = None,
) -> AsyncIterator[list[Post]]:
    """Stream cursor-paginated batches of Post objects directly from SQLite."""
    current_cursor = cursor_id
    clean_query = search_query.strip().lower()

    async with get_db(db_path) as db:
        while True:
            clauses: list[str] = []
            params: list[object] = [viewer_id]

            if current_cursor is not None:
                clauses.append("p.id < ?")
                params.append(current_cursor)
            if category and category != "All":
                clauses.append("p.category = ?")
                params.append(category)
            if clean_query:
                clauses.append(
                    "(LOWER(p.content) LIKE ? OR LOWER(u.display_name) LIKE ? OR LOWER(u.username) LIKE ?)"
                )
                like_term = f"%{clean_query}%"
                params.extend([like_term, like_term, like_term])

            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            params.append(batch_size)

            query_sql = f"""
                SELECT
                    p.id,
                    p.author_id,
                    p.category,
                    p.content,
                    p.created_at,
                    p.updated_at,
                    u.username AS author_username,
                    u.display_name AS author_display_name,
                    u.department AS author_department,
                    (SELECT COUNT(*) FROM post_likes pl WHERE pl.post_id = p.id) AS like_count,
                    EXISTS(
                        SELECT 1 FROM post_likes pl2
                        WHERE pl2.post_id = p.id AND pl2.user_id = ?
                    ) AS liked_by_me,
                    (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count
                FROM posts p
                JOIN users u ON u.id = p.author_id
                {where_sql}
                ORDER BY p.id DESC
                LIMIT ?
            """
            cursor = await db.execute(query_sql, params)
            rows = await cursor.fetchall()
            if not rows:
                break

            posts = [Post.from_row(row) for row in rows]
            post_ids = [p.id for p in posts]
            placeholders = ",".join("?" for _ in post_ids)
            c_cursor = await db.execute(
                f"""
                SELECT
                    c.id,
                    c.post_id,
                    c.author_id,
                    c.content,
                    c.created_at,
                    u.username AS author_username,
                    u.display_name AS author_display_name
                FROM comments c
                JOIN users u ON u.id = c.author_id
                WHERE c.post_id IN ({placeholders})
                ORDER BY c.id ASC
                """,
                post_ids,
            )
            comment_rows = await c_cursor.fetchall()
            post_map = {p.id: p for p in posts}
            for crow in comment_rows:
                comment = Comment.from_row(crow)
                if comment.post_id in post_map:
                    post_map[comment.post_id].comments.append(comment)

            yield posts
            if len(posts) < batch_size:
                break
            current_cursor = posts[-1].id
