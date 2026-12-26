"""Ingestion of occupancy reports from the (future) YOLO + OpenCV service.

The detector keeps RTSP URLs/credentials on its own host. This backend never stores,
receives or returns them: it only knows a camera_id, its facility and its health.
"""
import logging

from firebase_admin import db

from ..config import get_settings
from ..errors import AppError, Forbidden, NotFound, Conflict
from ..models import (CameraRegister, CameraStatus, DetectionResult, DetectionUpdate,
                      PhysicalStatus)
from . import slots as slot_svc
from .common import clean, now_ms, query_child

log = logging.getLogger(__name__)


def register_camera(data: CameraRegister) -> dict:
    if not db.reference(f"facilities/{data.facility_id}").get():
        raise NotFound("Facility not found")
    rec = clean({"camera_id": data.camera_id, "facility_id": data.facility_id,
                 "name": data.name, "role": data.role, "status": "unknown", "created_at": now_ms()})

    def fn(cur):
        if cur:
            raise Conflict("Camera already registered")
        return rec

    db.reference(f"cameras/{data.camera_id}").transaction(fn)
    return rec


def list_cameras() -> list[dict]:
    return list((db.reference("cameras").get() or {}).values())


def mark_camera_slots_unknown(camera_id: str) -> int:
    """Camera offline/unknown -> we can no longer vouch for its slots."""
    snap = query_child("slots", "camera_id", camera_id)
    n = 0
    for sid, s in snap.items():
        if s.get("occupancy_source") == "manual" or s.get("physical_status") == "unknown":
            continue  # admin overrides stay; already-unknown needs no write
        slot_svc.apply_physical_status(sid, PhysicalStatus.UNKNOWN, source="camera")
        n += 1
    return n


def process_detection(p: DetectionUpdate) -> DetectionResult:
    s = get_settings()
    cam = db.reference(f"cameras/{p.camera_id}").get()
    if not cam:
        raise NotFound("Camera is not registered")
    if cam.get("facility_id") != p.facility_id:
        raise Forbidden("Camera does not belong to this facility")

    now = now_ms()
    ts = p.timestamp or now
    if abs(now - ts) > s.detection_max_clock_skew_seconds * 1000:
        raise AppError("Detection timestamp is too old or in the future",
                       status_code=422, code="bad_timestamp")

    db.reference(f"cameras/{p.camera_id}").update(
        {"status": p.camera_status.value, "last_heartbeat": now})
    result = DetectionResult()

    if p.camera_status != CameraStatus.ONLINE:
        result.set_unknown = mark_camera_slots_unknown(p.camera_id)
        return result

    for d in p.detections:
        slot = db.reference(f"slots/{d.slot_id}").get()
        if not slot or slot.get("camera_id") != p.camera_id:
            result.rejected.append(d.slot_id)   # unknown slot / not covered by this camera
            continue
        if d.occupied is None:
            target = PhysicalStatus.UNKNOWN
        elif d.confidence < s.detection_min_confidence:
            result.ignored += 1                 # keep last trusted state
            continue
        else:
            target = PhysicalStatus.OCCUPIED if d.occupied else PhysicalStatus.AVAILABLE
        if slot.get("physical_status") == target.value and slot.get("occupancy_source") == "camera":
            result.unchanged += 1
            continue
        try:
            slot_svc.apply_physical_status(d.slot_id, target, source="camera",
                                           confidence=d.confidence, detected_at=ts)
            result.applied += 1
        except slot_svc.StaleUpdate:
            result.ignored += 1
    return result


def mark_stale_cameras() -> int:
    """Watchdog: a silent camera is treated as offline."""
    now, n = now_ms(), 0
    limit = get_settings().camera_timeout_seconds * 1000
    for cid, c in (db.reference("cameras").get() or {}).items():
        hb = c.get("last_heartbeat") or 0
        if c.get("status") == "offline" or (c.get("status") == "unknown" and not hb):
            continue
        if now - hb > limit:
            db.reference(f"cameras/{cid}").update({"status": "offline"})
            mark_camera_slots_unknown(cid)
            n += 1
    return n
