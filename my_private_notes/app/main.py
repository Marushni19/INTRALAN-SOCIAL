"""FastAPI application entrypoint for My Private Notes."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.database import init_db
from app.routes import auth, notes

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize SQLite schema on startup."""
    await init_db()
    yield


app = FastAPI(
    title="My Private Notes",
    description="Personal Secure Notes Manager with AES-256-GCM encryption at rest.",
    version=__version__,
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(notes.router)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_frontend() -> FileResponse:
    """Serve the single-page web interface."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    """Liveness check endpoint."""
    return {"status": "ok", "service": "my-private-notes", "version": __version__}
