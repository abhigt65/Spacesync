import base64
import json

import firebase_admin
from firebase_admin import credentials

from .config import get_settings


def init_firebase() -> None:
    """Initialise the Admin SDK once. Credentials come only from the environment."""
    try:
        firebase_admin.get_app()
        return
    except ValueError:
        pass

    s = get_settings()
    if not s.firebase_database_url:
        raise RuntimeError("Set FIREBASE_DATABASE_URL when PARKING_MODE=firebase.")
    if s.firebase_credentials_json:
        raw = s.firebase_credentials_json.strip()
        if not raw.startswith("{"):
            raw = base64.b64decode(raw).decode("utf-8")
        cred = credentials.Certificate(json.loads(raw))
    elif s.firebase_credentials_file:
        cred = credentials.Certificate(s.firebase_credentials_file)
    else:
        raise RuntimeError(
            "Set FIREBASE_CREDENTIALS_FILE or FIREBASE_CREDENTIALS_JSON in the environment."
        )
    firebase_admin.initialize_app(cred, {"databaseURL": s.firebase_database_url})
