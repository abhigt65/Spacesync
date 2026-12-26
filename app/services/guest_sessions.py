"""Create private, expiring guest capabilities for customer API requests."""
import hashlib
import secrets

from firebase_admin import db

from .common import now_ms

GUEST_SESSION_TTL_MS = 30 * 24 * 60 * 60 * 1000


def create_guest_session() -> dict:
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode("ascii")).hexdigest()
    now = now_ms()
    db.reference(f"guest_sessions/{digest}").set({
        "guest_session_id": digest,
        "created_at": now,
        "expires_at": now + GUEST_SESSION_TTL_MS,
    })
    return {"guest_token": token, "guest_session_id": digest,
            "expires_at": now + GUEST_SESSION_TTL_MS}
