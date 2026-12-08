"""Tests for lazy feed generators and async SQLite cursor streaming."""

from pathlib import Path

import pytest

from intrasocial.core.database import get_db, init_db
from intrasocial.models.domain import Post, utc_now_iso
from intrasocial.services.feed_generator import (
    async_feed_stream,
    feed_batch_generator,
    search_posts_generator,
)


def test_sync_feed_batch_and_search_generators() -> None:
    posts = [
        Post(id=i, author_id=1, content=f"Post number {i}", category="Engineering" if i % 2 == 0 else "General")
        for i in range(1, 8)
    ]
    batches = list(feed_batch_generator(posts, batch_size=3))
    assert [len(b) for b in batches] == [3, 3, 1]

    eng_posts = list(search_posts_generator(posts, query="number", category="Engineering"))
    assert [p.id for p in eng_posts] == [2, 4, 6]


@pytest.mark.asyncio
async def test_async_feed_stream_pagination(tmp_path: Path) -> None:
    db_file = tmp_path / "gen_test.db"
    await init_db(db_file)
    now = utc_now_iso()

    async with get_db(db_file) as db:
        await db.execute(
            """
            INSERT INTO users (username, display_name, department, bio, role, password_hash, public_key, encrypted_private_key, is_active, created_at)
            VALUES ('tester', 'Tester', 'Engineering', '', 'admin', 'h', 'pub', 'priv', 1, ?)
            """,
            (now,),
        )
        for i in range(1, 6):
            await db.execute(
                """
                INSERT INTO posts (author_id, category, content, created_at, updated_at)
                VALUES (1, 'General', ?, ?, ?)
                """,
                (f"Item {i}", now, now),
            )
        await db.commit()

    batches = [
        batch
        async for batch in async_feed_stream(viewer_id=1, batch_size=2, db_path=db_file)
    ]
    assert [len(b) for b in batches] == [2, 2, 1]
    assert [p.content for p in batches[0]] == ["Item 5", "Item 4"]
    assert [p.content for p in batches[2]] == ["Item 1"]
