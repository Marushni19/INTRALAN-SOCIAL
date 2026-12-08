# My Private Notes — Personal Secure Notes Manager

A full-stack, end-to-end encrypted personal notes web application built with **FastAPI**, **SQLite (`aiosqlite`)**, **AES-256-GCM cryptography**, and a responsive **Light/Dark Rich Text SPA**.

## Key Features

- **Authentication & Recovery**: Email/password registration and login with PBKDF2-HMAC-SHA256 (310,000 iterations), recovery-key-backed password reset that preserves encrypted notes, and explicit logout.
- **Encryption at Rest**: Every user receives a unique 256-bit Data Encryption Key (DEK) wrapped with both their password and personal recovery key. Note titles and rich-text contents are encrypted with **AES-256-GCM** (unique 96-bit nonce per field + owner-bound AAD) before storage.
- **Session Security & Auto-Logout**: Bearer session tokens are SHA-256 hashed in SQLite, session DEKs are wrapped with a server master key, and both client and server enforce configurable inactivity timeouts.
- **Rich Text & Productivity**: Formatting toolbar (headings, bold, italic, underline, lists, checklists, quotes, code blocks, links), debounced auto-save, categories, tags, search by title/content, recently updated view, favorites, and archive.
- **Responsive Design**: Clean minimal interface with instant Light/Dark themes and mobile drawer navigation.

## Setup Instructions

From `my_private_notes/` in Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

Open http://localhost:8080 in your browser.

## Database & Environment Configuration

| Variable | Default | Description |
| :--- | :--- | :--- |
| `MPN_DB_PATH` | `data/private_notes.db` | SQLite database file path |
| `MPN_HOST` | `0.0.0.0` | Server bind address |
| `MPN_PORT` | `8080` | HTTP port |
| `MPN_INACTIVITY_MINUTES` | `15` | Default idle timeout before auto-logout |
| `MPN_EXPOSE_RESET_TOKEN` | `1` | Returns reset code in local dev mode (set `0` when wiring SMTP) |

## Running Tests

```powershell
pytest -v
```
