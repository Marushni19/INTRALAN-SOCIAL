"""FastAPI application entrypoint for IntraSocial REST API."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from intrasocial import __version__
from intrasocial.api.routes import auth, integrations, messages, posts
from intrasocial.core.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Ensure SQLite schema is initialized before serving requests."""
    await init_db()
    yield


app = FastAPI(
    title="IntraSocial REST API",
    description="LAN-based internal social platform with X25519 + AES-256-GCM E2EE messaging.",
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(posts.router, prefix="/api/v1")
app.include_router(messages.router, prefix="/api/v1")
app.include_router(integrations.router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    """Unauthenticated liveness probe for LAN monitoring."""
    return {"status": "ok", "service": "intrasocial-api", "version": __version__}
