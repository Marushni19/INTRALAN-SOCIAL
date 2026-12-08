# IntraSocial - LAN-Based Internal Social Media Platform

IntraSocial is a self-hosted, LAN-accessible internal collaboration and messaging platform built in Python.

## Features & Python Architecture

- **OOP Domain Layer (`intrasocial/models/domain.py`)**: `User`, `Post`, `Comment`, and `Message` classes with validation, role helpers, and serialization.
- **Decorators (`intrasocial/core/decorators.py`)**: `@require_auth`, `@require_role`, `@require_owner`, and `@audit_log` enforcing authentication, RBAC, ownership, and security logging.
- **Generators (`intrasocial/services/feed_generator.py`)**: Lazy cursor-paginated feed streaming (`async_feed_stream`), batch slicing (`feed_batch_generator`), and incremental search filtering (`search_posts_generator`).
- **Async I/O (`intrasocial/services/async_client.py`, `intrasocial/core/database.py`)**: Non-blocking SQLite access (`aiosqlite`) and concurrent API requests (`httpx.AsyncClient` + `asyncio.gather`).
- **REST API (`intrasocial/api/`)**: FastAPI `/api/v1` endpoints for authentication, profiles, posts, comments, E2EE message relay, and outbound LAN webhooks, with interactive OpenAPI docs at `/docs`.
- **End-to-End Encryption (`intrasocial/core/crypto.py`)**: Direct messages encrypted locally via **X25519 ECDH + HKDF-SHA256 + AES-256-GCM**. User private keys are encrypted at rest with **PBKDF2-HMAC-SHA256 + AES-256-GCM** and unlocked only in the user's active session.
- **Mobile-Friendly Streamlit UI (`intrasocial/ui/`)**: Clean, zero-emoji corporate interface responsive on desktop and mobile browsers over LAN.

## Setup & Running Commands (Windows PowerShell)

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Launch IntraSocial (FastAPI REST API + Streamlit UI on 0.0.0.0)
python run.py
```

Open the printed **LAN / Mobile URL** (`http://<YOUR_LAN_IP>:8501`) from any computer or smartphone on the same local network.

## Running Tests

```powershell
pytest -v
```
