import time
import uuid

from firebase_admin import db, exceptions as fb_exceptions


def now_ms() -> int:
    return int(time.time() * 1000)


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12].upper()}"


def clean(d: dict) -> dict:
    """Drop None values (Firebase treats null as 'delete')."""
    return {k: v for k, v in d.items() if v is not None}


def query_child(path: str, child: str, value) -> dict:
    """Use a deployed Realtime Database index, with a safe small-data fallback."""
    try:
        return db.reference(path).order_by_child(child).equal_to(value).get() or {}
    except fb_exceptions.InvalidArgumentError as exc:
        if "Index not defined" not in str(exc):
            raise
        records = db.reference(path).get() or {}
        if not isinstance(records, dict):
            return {}
        return {key: record for key, record in records.items()
                if isinstance(record, dict) and record.get(child) == value}
