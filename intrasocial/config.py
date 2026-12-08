"""Configuration settings for IntraSocial."""

from __future__ import annotations

import os
import secrets
import socket
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = Path(os.getenv("INTRASOCIAL_DB_PATH", str(DATA_DIR / "intrasocial.db")))
SECRET_FILE = DATA_DIR / ".jwt_secret"


def _load_or_create_jwt_secret() -> str:
    """Return a persistent per-instance secret for signing JWT access tokens."""
    env_secret = os.getenv("INTRASOCIAL_JWT_SECRET")
    if env_secret:
        return env_secret
    if SECRET_FILE.exists():
        stored = SECRET_FILE.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_urlsafe(48)
    SECRET_FILE.write_text(generated, encoding="utf-8")
    return generated


JWT_SECRET = _load_or_create_jwt_secret()
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_MINUTES = int(os.getenv("INTRASOCIAL_JWT_MINUTES", "480"))

API_HOST = os.getenv("INTRASOCIAL_API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("INTRASOCIAL_API_PORT", "8000"))
UI_HOST = os.getenv("INTRASOCIAL_UI_HOST", "0.0.0.0")
UI_PORT = int(os.getenv("INTRASOCIAL_UI_PORT", "8501"))
API_BASE_URL = os.getenv("INTRASOCIAL_API_URL", f"http://127.0.0.1:{API_PORT}")

PBKDF2_ITERATIONS = 310_000
MAX_POST_LENGTH = 2_000
MAX_COMMENT_LENGTH = 800
MAX_MESSAGE_LENGTH = 4_000
FEED_PAGE_SIZE = 10


def get_lan_ip() -> str:
    """Best-effort detection of the primary LAN IPv4 address."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        sock.close()
    return ip
