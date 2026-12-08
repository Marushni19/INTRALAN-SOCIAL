"""Async I/O client for concurrent REST API fetching from the Streamlit UI."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from intrasocial.config import API_BASE_URL


class AsyncIntraSocialClient:
    """Non-blocking REST client using httpx.AsyncClient and asyncio.gather."""

    def __init__(self, base_url: str = API_BASE_URL, token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        async with httpx.AsyncClient(base_url=self.base_url, timeout=10.0) as client:
            response = await client.request(
                method,
                path,
                headers=self._headers(),
                json=json_body,
                params=params,
            )
            if response.status_code >= 400:
                detail = response.text
                try:
                    detail = response.json().get("detail", detail)
                except ValueError:
                    pass
                raise RuntimeError(f"API error ({response.status_code}): {detail}")
            if response.status_code == 204 or not response.content:
                return None
            return response.json()

    async def register(
        self,
        username: str,
        display_name: str,
        password: str,
        department: str,
        public_key: str,
        encrypted_private_key: str,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/auth/register",
            json_body={
                "username": username,
                "display_name": display_name,
                "password": password,
                "department": department,
                "public_key": public_key,
                "encrypted_private_key": encrypted_private_key,
            },
        )

    async def login(self, username: str, password: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/auth/login",
            json_body={"username": username, "password": password},
        )

    async def fetch_workspace_snapshot(
        self,
        category: str = "All",
        search: str = "",
        limit: int = 10,
    ) -> dict[str, Any]:
        """Concurrently fetch user profile, feed batch, colleague directory, and LAN health."""
        feed_params: dict[str, Any] = {"limit": limit}
        if category and category != "All":
            feed_params["category"] = category
        if search.strip():
            feed_params["search"] = search.strip()

        async with httpx.AsyncClient(base_url=self.base_url, timeout=10.0) as client:
            headers = self._headers()
            me_task = client.get("/api/v1/users/me", headers=headers)
            feed_task = client.get("/api/v1/posts", headers=headers, params=feed_params)
            users_task = client.get("/api/v1/users", headers=headers)
            health_task = client.get("/api/v1/integrations/status", headers=headers)

            me_resp, feed_resp, users_resp, health_resp = await asyncio.gather(
                me_task, feed_task, users_task, health_task
            )
            for resp in (me_resp, feed_resp, users_resp, health_resp):
                if resp.status_code >= 400:
                    raise RuntimeError(f"API error ({resp.status_code}): {resp.text}")

            return {
                "me": me_resp.json(),
                "feed": feed_resp.json(),
                "users": users_resp.json(),
                "status": health_resp.json(),
            }

    async def fetch_feed_page(
        self,
        cursor_id: int | None = None,
        limit: int = 10,
        category: str = "All",
        search: str = "",
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if cursor_id is not None:
            params["cursor_id"] = cursor_id
        if category and category != "All":
            params["category"] = category
        if search.strip():
            params["search"] = search.strip()
        return await self._request("GET", "/api/v1/posts", params=params)

    async def create_post(self, content: str, category: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/posts",
            json_body={"content": content, "category": category},
        )

    async def toggle_like(self, post_id: int) -> dict[str, Any]:
        return await self._request("POST", f"/api/v1/posts/{post_id}/like")

    async def delete_post(self, post_id: int) -> None:
        await self._request("DELETE", f"/api/v1/posts/{post_id}")

    async def add_comment(self, post_id: int, content: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/api/v1/posts/{post_id}/comments",
            json_body={"content": content},
        )

    async def update_profile(
        self, display_name: str, department: str, bio: str
    ) -> dict[str, Any]:
        return await self._request(
            "PATCH",
            "/api/v1/users/me",
            json_body={
                "display_name": display_name,
                "department": department,
                "bio": bio,
            },
        )

    async def fetch_conversation(self, peer_id: int) -> list[dict[str, Any]]:
        return await self._request("GET", f"/api/v1/messages/conversation/{peer_id}")

    async def send_encrypted_message(
        self,
        recipient_id: int,
        ciphertext: str,
        nonce: str,
        sender_pub_key: str,
        key_version: int = 1,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/messages",
            json_body={
                "recipient_id": recipient_id,
                "ciphertext": ciphertext,
                "nonce": nonce,
                "sender_pub_key": sender_pub_key,
                "key_version": key_version,
            },
        )

    async def fetch_webhooks_and_audit(self) -> dict[str, Any]:
        async with httpx.AsyncClient(base_url=self.base_url, timeout=10.0) as client:
            headers = self._headers()
            hooks_resp, audit_resp = await asyncio.gather(
                client.get("/api/v1/integrations/webhooks", headers=headers),
                client.get("/api/v1/integrations/audit", headers=headers),
            )
            return {
                "webhooks": hooks_resp.json() if hooks_resp.status_code == 200 else [],
                "audit_logs": audit_resp.json() if audit_resp.status_code == 200 else [],
            }

    async def create_webhook(
        self, name: str, target_url: str, event_type: str, secret_token: str
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/integrations/webhooks",
            json_body={
                "name": name,
                "target_url": target_url,
                "event_type": event_type,
                "secret_token": secret_token,
            },
        )

    async def delete_webhook(self, hook_id: int) -> None:
        await self._request("DELETE", f"/api/v1/integrations/webhooks/{hook_id}")


def run_async(coro: Any) -> Any:
    """Execute an async coroutine safely from synchronous Streamlit script runs."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # Fallback when called inside an active event loop.
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()
