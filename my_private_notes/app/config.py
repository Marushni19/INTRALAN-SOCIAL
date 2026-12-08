"""Configuration settings for My Private Notes."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = Path(os.getenv("MPN_DB_PATH", str(DATA_DIR / "private_notes.db")))
SESSION_KEY_FILE = DATA_DIR / ".session_master_key"


def _load_or_create_session_key() -> bytes:
    """Return a persistent 32-byte key used to wrap in-session DEKs at rest."""
    env_hex = os.getenv("MPN_SESSION_KEY_HEX")
    if env_hex:
        return bytes.fromhex(env_hex)
    if SESSION_KEY_FILE.exists():
        raw = SESSION_KEY_FILE.read_bytes()
        if len(raw) == 32:
            return raw
    generated = secrets.token_bytes(32)
    SESSION_KEY_FILE.write_bytes(generated)
    return generated


SERVER_SESSION_KEY = _load_or_create_session_key()

HOST = os.getenv("MPN_HOST", "0.0.0.0")
PORT = int(os.getenv("MPN_PORT", "8080"))

PBKDF2_ITERATIONS = 310_000
DEFAULT_INACTIVITY_MINUTES = int(os.getenv("MPN_INACTIVITY_MINUTES", "15"))
PASSWORD_RESET_TTL_MINUTES = 15
EXPOSE_LOCAL_RESET_TOKEN = os.getenv("MPN_EXPOSE_RESET_TOKEN", "1") == "1"
