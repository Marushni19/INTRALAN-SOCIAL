"""External LAN integration service for outbound webhooks and diagnostics."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

import httpx

from intrasocial.core.database import get_db
from intrasocial.models.domain import utc_now_iso


async def dispatch_webhooks(event_type: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Asynchronously deliver an event payload to all enabled LAN webhooks."""
    async with get_db() as db:
        cursor = await db.execute(
            """
            SELECT id, name, target_url, secret_token
            FROM webhooks
            WHERE enabled = 1 AND event_type = ?
            """,
            (event_type,),
        )
        hooks = await cursor.fetchall()

    if not hooks:
        return []

    body = json.dumps(
        {"event": event_type, "timestamp": utc_now_iso(), "data": payload},
        separators=(",", ":"),
    ).encode("utf-8")

    results: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=4.0) as client:
        for hook in hooks:
            headers = {"Content-Type": "application/json", "X-IntraSocial-Event": event_type}
            secret = str(hook["secret_token"])
            if secret:
                sig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
                headers["X-IntraSocial-Signature"] = f"sha256={sig}"
            try:
                resp = await client.post(str(hook["target_url"]), content=body, headers=headers)
                results.append(
                    {"id": int(hook["id"]), "name": str(hook["name"]), "status": resp.status_code}
                )
            except httpx.HTTPError as exc:
                results.append(
                    {"id": int(hook["id"]), "name": str(hook["name"]), "error": str(exc)}
                )
    return results
