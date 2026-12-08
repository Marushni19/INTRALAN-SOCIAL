"""Cryptography, session wrapping, and rich-text HTML sanitization."""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import os
import re
import secrets
from datetime import datetime, timezone
from html.parser import HTMLParser

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import PBKDF2_ITERATIONS, SERVER_SESSION_KEY

RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._@+\-]{3,160}$")

ALLOWED_TAGS = {
    "p",
    "br",
    "b",
    "strong",
    "i",
    "em",
    "u",
    "s",
    "strike",
    "h1",
    "h2",
    "h3",
    "ul",
    "ol",
    "li",
    "blockquote",
    "pre",
    "code",
    "div",
    "span",
    "a",
    "hr",
    "input",
    "label",
}
VOID_TAGS = {"br", "hr", "input"}
DROP_CONTENT_TAGS = {"script", "style", "iframe", "object", "embed", "svg", "noscript"}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().isoformat()


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text.encode("ascii"))


def normalize_username(username: str) -> str:
    cleaned = username.strip().lower()
    if not USERNAME_PATTERN.match(cleaned):
        raise ValueError("Username must be 3-160 characters (letters, numbers, . _ - @).")
    return cleaned


def validate_password_strength(password: str) -> None:
    if len(password) < 4:
        raise ValueError("Password must be at least 4 characters long.")


def hash_secret(secret: str) -> str:
    """Hash a password or recovery key using PBKDF2-HMAC-SHA256."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"{_b64e(salt)}${_b64e(digest)}"


def verify_secret(secret: str, stored_hash: str) -> bool:
    """Verify a password or recovery key in constant time."""
    try:
        salt_b64, digest_b64 = stored_hash.split("$", 1)
        salt = _b64d(salt_b64)
        expected = _b64d(digest_b64)
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return hmac.compare_digest(candidate, expected)


def hash_token(token: str) -> str:
    """Return hex SHA-256 digest of a bearer/reset token for DB lookup."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_dek() -> bytes:
    """Generate a random 256-bit Data Encryption Key (DEK)."""
    return os.urandom(32)


def generate_recovery_key() -> str:
    """Generate a readable 20-character recovery key formatted in 4-char groups."""
    chars = [secrets.choice(RECOVERY_ALPHABET) for _ in range(20)]
    return "-".join("".join(chars[i : i + 4]) for i in range(0, 20, 4))


def wrap_dek(dek: bytes, secret: str) -> str:
    """Encrypt a user's DEK with a KEK derived from their password or recovery key."""
    salt = os.urandom(16)
    kek = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    nonce = os.urandom(12)
    ciphertext = AESGCM(kek).encrypt(nonce, dek, b"mpn-dek-wrap-v1")
    return f"{_b64e(salt)}${_b64e(nonce)}${_b64e(ciphertext)}"


def unwrap_dek(wrapped_bundle: str, secret: str) -> bytes:
    """Decrypt a user's DEK using their password or recovery key."""
    salt_b64, nonce_b64, ct_b64 = wrapped_bundle.split("$", 2)
    kek = hashlib.pbkdf2_hmac(
        "sha256", secret.encode("utf-8"), _b64d(salt_b64), PBKDF2_ITERATIONS
    )
    return AESGCM(kek).decrypt(_b64d(nonce_b64), _b64d(ct_b64), b"mpn-dek-wrap-v1")


def wrap_session_dek(dek: bytes) -> str:
    """Encrypt an active session's DEK with the server's session master key."""
    nonce = os.urandom(12)
    ct = AESGCM(SERVER_SESSION_KEY).encrypt(nonce, dek, b"mpn-session-v1")
    return f"{_b64e(nonce)}${_b64e(ct)}"


def unwrap_session_dek(bundle: str) -> bytes:
    """Decrypt an active session's DEK."""
    nonce_b64, ct_b64 = bundle.split("$", 1)
    return AESGCM(SERVER_SESSION_KEY).decrypt(_b64d(nonce_b64), _b64d(ct_b64), b"mpn-session-v1")


def encrypt_text(plaintext: str, dek: bytes, user_id: int) -> tuple[str, str]:
    """Encrypt note title or content with AES-256-GCM bound to user_id."""
    nonce = os.urandom(12)
    aad = f"mpn:v1:user:{user_id}".encode("ascii")
    ct = AESGCM(dek).encrypt(nonce, plaintext.encode("utf-8"), aad)
    return _b64e(ct), _b64e(nonce)


def decrypt_text(ciphertext_b64: str, nonce_b64: str, dek: bytes, user_id: int) -> str:
    """Decrypt note title or content and verify owner AAD."""
    aad = f"mpn:v1:user:{user_id}".encode("ascii")
    raw = AESGCM(dek).decrypt(_b64d(nonce_b64), _b64d(ciphertext_b64), aad)
    return raw.decode("utf-8")


class _SafeHTMLSanitizer(HTMLParser):
    """Allowlist HTML sanitizer preventing XSS while keeping rich-text structure."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self._drop_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l in DROP_CONTENT_TAGS:
            self._drop_depth += 1
            return
        if self._drop_depth > 0 or tag_l not in ALLOWED_TAGS:
            return

        safe_attrs: list[str] = []
        attr_dict = {k.lower(): (v or "") for k, v in attrs}

        if tag_l == "a":
            href = attr_dict.get("href", "").strip()
            if href.startswith(("http://", "https://", "mailto:")):
                safe_attrs.append(f'href="{html.escape(href, quote=True)}"')
                safe_attrs.append('target="_blank"')
                safe_attrs.append('rel="noopener noreferrer"')
        elif tag_l == "input":
            if attr_dict.get("type", "").lower() != "checkbox":
                return
            safe_attrs.append('type="checkbox"')
            if "checked" in attr_dict:
                safe_attrs.append("checked")
            safe_attrs.append('class="note-checkbox"')
        elif tag_l in ("div", "label", "span"):
            cls = attr_dict.get("class", "")
            allowed_classes = {
                c for c in cls.split() if c in ("checklist-item", "checklist-text")
            }
            if allowed_classes:
                safe_attrs.append(f'class="{" ".join(sorted(allowed_classes))}"')

        attr_str = f" {' '.join(safe_attrs)}" if safe_attrs else ""
        self.parts.append(f"<{tag_l}{attr_str}>")

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in DROP_CONTENT_TAGS:
            if self._drop_depth > 0:
                self._drop_depth -= 1
            return
        if self._drop_depth > 0 or tag_l not in ALLOWED_TAGS or tag_l in VOID_TAGS:
            return
        self.parts.append(f"</{tag_l}>")

    def handle_data(self, data: str) -> None:
        if self._drop_depth == 0:
            self.parts.append(html.escape(data))

    def handle_entityref(self, name: str) -> None:
        if self._drop_depth == 0:
            self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._drop_depth == 0:
            self.parts.append(f"&#{name};")


def sanitize_rich_html(raw_html: str) -> str:
    """Strip unsafe tags/attributes from rich-text note HTML."""
    parser = _SafeHTMLSanitizer()
    parser.feed(raw_html or "")
    parser.close()
    return "".join(parser.parts)


def html_to_plain_text(safe_html: str) -> str:
    """Extract clean plain text from sanitized note HTML for search & snippets."""
    spaced = re.sub(r"</?(p|div|br|li|h1|h2|h3|blockquote|pre|hr)[^>]*>", " ", safe_html)
    stripped = re.sub(r"<[^>]+>", "", spaced)
    unescaped = html.unescape(stripped)
    return re.sub(r"\s+", " ", unescaped).strip()
