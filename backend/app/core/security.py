"""
Token helpers for session-scoped camera connection links.

Tokens are opaque random strings; only their SHA-256 hash is persisted in the
database. The raw token is embedded once in a camera's join URL and never
stored in plaintext, so a leaked database cannot be used to reconstruct join
links.
"""
import hashlib
import secrets


def generate_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hex_digest) for a new camera connection link."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    """SHA-256 hex digest of a raw token, for DB lookups/comparisons."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
