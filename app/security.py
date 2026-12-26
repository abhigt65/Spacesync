import hmac
import hashlib
import re
import time
from typing import Optional

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import db
from firebase_admin import auth as fb_auth
from pydantic import BaseModel

from .config import get_settings
from .errors import Forbidden, ServiceUnavailable, Unauthorized

_bearer = HTTPBearer(auto_error=False)


class CurrentUser(BaseModel):
    uid: str
    email: Optional[str] = None
    role: str = "user"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def get_current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> CurrentUser:
    """Verify a Firebase Auth ID token. Role comes from the signed custom claim `role`."""
    if creds is None or not creds.credentials:
        raise Unauthorized("Missing bearer token")
    return _verify_firebase_token(creds.credentials)


def _verify_firebase_token(token: str) -> CurrentUser:
    try:
        decoded = fb_auth.verify_id_token(
            token, check_revoked=get_settings().auth_check_revoked
        )
    except (fb_auth.InvalidIdTokenError, fb_auth.ExpiredIdTokenError,
            fb_auth.RevokedIdTokenError, ValueError):
        raise Unauthorized("Invalid or expired token")
    except fb_auth.CertificateFetchError:
        raise ServiceUnavailable("Authentication service temporarily unavailable")
    role = "admin" if decoded.get("role") == "admin" else "user"
    return CurrentUser(uid=decoded["uid"], email=decoded.get("email"), role=role)


def get_customer(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    x_parkvision_guest: Optional[str] = Header(default=None),
) -> CurrentUser:
    """Accept an existing Firebase user or an unguessable, browser-held guest capability."""
    if creds is not None and creds.credentials:
        return _verify_firebase_token(creds.credentials)
    if not x_parkvision_guest or not re.fullmatch(r"[A-Za-z0-9_-]{43}", x_parkvision_guest):
        raise Unauthorized("A valid guest session is required")
    digest = hashlib.sha256(x_parkvision_guest.encode("ascii")).hexdigest()
    session = db.reference(f"guest_sessions/{digest}").get()
    if not session or session.get("expires_at", 0) <= int(time.time() * 1000):
        raise Unauthorized("Guest session expired; start a new guest session")
    uid = "guest_" + digest
    return CurrentUser(uid=uid, role="guest")


def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not user.is_admin:
        raise Forbidden("Administrator access required")
    return user


def verify_operator(x_operator_key: Optional[str] = Header(default=None)) -> None:
    """Staff console access. Fails closed when no key is configured."""
    keys = get_settings().operator_key_list
    if not keys:
        raise ServiceUnavailable("Operator access is not configured (set OPERATOR_API_KEYS)")
    supplied = (x_operator_key or "").encode()
    ok = False
    for k in keys:
        ok |= hmac.compare_digest(supplied, k.encode())
    if not ok:
        raise Unauthorized("Invalid operator key")


def verify_detector(x_detector_key: Optional[str] = Header(default=None)) -> None:
    """Machine-to-machine auth for the YOLO/OpenCV service (shared secret, constant-time compare)."""
    keys = get_settings().detector_key_list
    if not keys:
        raise ServiceUnavailable("Detector ingestion is not configured")  # fail closed
    supplied = (x_detector_key or "").encode()
    ok = False
    for k in keys:
        ok |= hmac.compare_digest(supplied, k.encode())
    if not ok:
        raise Unauthorized("Invalid detector key")
