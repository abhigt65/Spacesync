"""Slot state machine.

Private source of truth : /slots/{slot_id}          (physical state, reservation, session, ...)
Public projection       : /public_slots/{slot_id}   (what the frontend listens to in real time)

Displayed status is always DERIVED from the private record so booking state and
physical occupancy can never disagree:
    physical occupied OR vehicle session      -> Occupied
    live reservation (booked / in use)        -> Reserved
    physical available                        -> Available
    anything else (camera offline, never seen)-> Unknown
"""
import logging
from typing import Optional

from firebase_admin import db

from ..errors import Conflict, NotFound, AppError
from ..models import FacilityCreate, NavigationLayout, PhysicalStatus, SlotCreate, SlotStatus
from .common import clean, now_ms, query_child

log = logging.getLogger(__name__)

RESERVATION_KEYS = ("booking_id", "booking_in_use", "reserved_until")


class StaleUpdate(Exception):
    """A detection older than the one already applied to the slot."""


# ---------- pure helpers ----------
def clear_reservation(slot: dict) -> None:
    for k in RESERVATION_KEYS:
        slot[k] = None


def reservation_valid(slot: dict, now: int) -> bool:
    if not slot.get("booking_id"):
        return False
    return bool(slot.get("booking_in_use")) or (slot.get("reserved_until") or 0) > now


def derive_status(slot: dict, now: Optional[int] = None) -> str:
    now = now or now_ms()
    if slot.get("physical_status") == "occupied" or slot.get("session_id"):
        return "Occupied"
    if reservation_valid(slot, now):
        return "Reserved"
    if slot.get("physical_status") == "available":
        return "Available"
    return "Unknown"


def public_view(slot: dict) -> dict:
    now = now_ms()
    status = derive_status(slot, now)
    return {
        "slot_id": slot["slot_id"],
        "facility_id": slot["facility_id"],
        "zone": slot["zone"],
        "floor": slot.get("floor"),
        "row": slot.get("row"),
        "column": slot.get("column"),
        "status": status,
        "is_demo": bool(slot.get("is_demo", False)),
        "needs_verification": bool(slot.get("needs_verification", False)),
        "reserved_until": slot.get("reserved_until")
        if status == "Reserved" and not slot.get("booking_in_use") else None,
        "updated_at": slot.get("updated_at") or now,
    }


def to_out(slot: dict) -> dict:
    """Shape for API responses: live status, no private ids."""
    v = public_view(slot)
    v["physical_status"] = slot.get("physical_status", "unknown")
    return v


# ---------- real-time publishing ----------
def publish_slot(slot: dict) -> None:
    view = public_view(slot)

    def fn(cur):
        # never let an older write overwrite a newer one
        if cur and (cur.get("updated_at") or 0) > view["updated_at"]:
            return cur
        return view

    try:
        db.reference(f"public_slots/{view['slot_id']}").transaction(fn)
    except Exception:
        log.exception("Failed to publish slot %s", view["slot_id"])


def compute_summary(facility_id: str) -> dict:
    snap = query_child("slots", "facility_id", facility_id)
    now = now_ms()
    blank = lambda: {"total": 0, "available": 0, "occupied": 0, "reserved": 0, "unknown": 0}
    summary, zones = blank(), {}
    for s in snap.values():
        key = derive_status(s, now).lower()
        z = zones.setdefault(s.get("zone", "-"), blank())
        for bucket in (summary, z):
            bucket["total"] += 1
            bucket[key] += 1
    return {"facility_id": facility_id, **summary, "zones": zones, "updated_at": now}


def refresh_facility_summary(facility_id: str) -> None:
    try:
        db.reference(f"facility_summary/{facility_id}").set(compute_summary(facility_id))
    except Exception:
        log.exception("Failed to refresh summary for %s", facility_id)


def after_change(slot: dict) -> None:
    publish_slot(slot)
    refresh_facility_summary(slot["facility_id"])


# ---------- side effects shared by detection / booking / vehicle flows ----------
def set_booking_status(booking_id: str, new: str, allowed_from: set) -> bool:
    changed = {"ok": False}

    def fn(b):
        changed["ok"] = False
        if not b:
            raise NotFound("Booking not found")
        if b.get("status") not in allowed_from:
            return b
        b["status"] = new
        if new in ("completed", "cancelled", "expired"):
            b["ended_at"] = now_ms()
        changed["ok"] = True
        return b

    try:
        db.reference(f"bookings/{booking_id}").transaction(fn)
    except NotFound:
        return False
    return changed["ok"]


def close_session(session_id: str) -> Optional[dict]:
    holder = {}

    def fn(s):
        holder.clear()
        if not s:
            raise NotFound("Session not found")
        if s.get("status") != "active":
            return s
        s["status"] = "completed"
        s["exit_time"] = now_ms()
        holder["vehicle_id"] = s.get("vehicle_id")
        return s

    try:
        result = db.reference(f"parking_sessions/{session_id}").transaction(fn)
    except NotFound:
        return None
    vid = holder.get("vehicle_id")
    if vid:
        ref = db.reference(f"active_sessions/{vid}")
        if ref.get() == session_id:
            ref.delete()
    return result


def run_side_effects(out: dict) -> None:
    if out.get("booking_in_use"):
        set_booking_status(out["booking_in_use"], "in_use", {"active"})
    if out.get("booking_expired"):
        set_booking_status(out["booking_expired"], "expired", {"active"})
    if out.get("booking_complete"):
        set_booking_status(out["booking_complete"], "completed", {"in_use", "active"})
    if out.get("session_close"):
        close_session(out["session_close"])


# ---------- facilities & slots ----------
def create_facility(data: FacilityCreate) -> dict:
    rec = clean({"facility_id": data.facility_id, "name": data.name,
                 "navigation_layout": data.navigation_layout.model_dump() if data.navigation_layout else None,
                 "created_at": now_ms()})

    def fn(cur):
        if cur:
            raise Conflict("Facility already exists")
        return rec

    db.reference(f"facilities/{data.facility_id}").transaction(fn)
    return rec


def set_facility_navigation(facility_id: str, layout: NavigationLayout) -> dict:
    updated = {}

    def apply(current):
        if not current:
            raise NotFound("Facility not found")
        updated.clear()
        updated.update(current)
        updated["navigation_layout"] = layout.model_dump()
        return updated

    db.reference(f"facilities/{facility_id}").transaction(apply)
    return updated


def create_slot(data: SlotCreate) -> dict:
    if not db.reference(f"facilities/{data.facility_id}").get():
        raise NotFound("Facility not found")
    if data.camera_id:
        cam = db.reference(f"cameras/{data.camera_id}").get()
        if not cam or cam.get("facility_id") != data.facility_id:
            raise NotFound("Camera not found in this facility")
    now = now_ms()
    rec = clean({
        "slot_id": data.slot_id, "facility_id": data.facility_id, "zone": data.zone,
        "floor": data.floor, "row": data.row, "column": data.column,
        "camera_id": data.camera_id, "physical_status": "unknown", "status": "Unknown",
        "created_at": now, "updated_at": now,
    })

    def fn(cur):
        if cur:
            raise Conflict("Slot already exists")
        return rec

    db.reference(f"slots/{data.slot_id}").transaction(fn)
    after_change(rec)
    return rec


def get_slot(slot_id: str) -> dict:
    slot = db.reference(f"slots/{slot_id}").get()
    if not slot:
        raise NotFound("Slot not found")
    return slot


def list_slots(facility_id: Optional[str] = None, zone: Optional[str] = None,
               status: Optional[SlotStatus] = None) -> list[dict]:
    if facility_id:
        snap = query_child("slots", "facility_id", facility_id)
    else:
        snap = db.reference("slots").get()
    out = []
    for s in (snap or {}).values():
        o = to_out(s)
        if zone and o["zone"] != zone:
            continue
        if status and o["status"] != status.value:
            continue
        out.append(o)
    out.sort(key=lambda x: (x["facility_id"], x["zone"], x["slot_id"]))
    return out


# ---------- state transitions ----------
def apply_physical_status(slot_id: str, new, *, source: str, confidence: Optional[float] = None,
                          detected_at: Optional[int] = None) -> dict:
    """Atomically change the physical state and reconcile reservation + session."""
    newv = new.value if isinstance(new, PhysicalStatus) else new
    out: dict = {}

    def fn(slot):
        out.clear()
        if not slot:
            raise NotFound("Slot not found")
        now = now_ms()
        if detected_at and (slot.get("last_detection_at") or 0) > detected_at:
            raise StaleUpdate()
        if newv == "occupied":
            bid = slot.get("booking_id")
            if bid and not slot.get("booking_in_use"):
                if (slot.get("reserved_until") or 0) > now:
                    slot["booking_in_use"] = True          # reserved car arrived
                    out["booking_in_use"] = bid
                else:
                    out["booking_expired"] = bid           # reservation had lapsed
                    clear_reservation(slot)
        elif newv == "available":                          # car left
            if slot.get("session_id"):
                out["session_close"] = slot["session_id"]
                slot["session_id"] = None
            if slot.get("booking_in_use"):
                out["booking_complete"] = slot.get("booking_id")
                clear_reservation(slot)
        slot["physical_status"] = newv
        slot["occupancy_source"] = source
        slot["detection_confidence"] = confidence
        if detected_at:
            slot["last_detection_at"] = detected_at
        slot["status"] = derive_status(slot, now)
        slot["updated_at"] = now
        return slot

    slot = db.reference(f"slots/{slot_id}").transaction(fn)
    run_side_effects(out)
    after_change(slot)
    return slot


def admin_set_status(slot_id: str, status: SlotStatus) -> dict:
    if status == SlotStatus.RESERVED:
        raise AppError("'Reserved' is set only through the booking API",
                       status_code=400, code="invalid_status")
    mapping = {SlotStatus.AVAILABLE: PhysicalStatus.AVAILABLE,
               SlotStatus.OCCUPIED: PhysicalStatus.OCCUPIED,
               SlotStatus.UNKNOWN: PhysicalStatus.UNKNOWN}
    slot = apply_physical_status(slot_id, mapping[status], source="manual")
    return to_out(slot)


def reserve_slot(slot_id: str, booking_id: str, expires_at: int) -> dict:
    """Atomic compare-and-set: only one caller can ever win a slot."""
    out: dict = {}

    def fn(slot):
        out.clear()
        if not slot:
            raise NotFound("Slot not found")
        now = now_ms()
        bid = slot.get("booking_id")
        if bid and not slot.get("booking_in_use") and (slot.get("reserved_until") or 0) <= now:
            out["superseded"] = bid                        # lapsed reservation, sweeper hasn't run yet
            clear_reservation(slot)
        current = derive_status(slot, now)
        if current != "Available":
            raise Conflict(f"Slot is not available (currently {current})", code="slot_unavailable")
        slot["booking_id"] = booking_id
        slot["reserved_until"] = expires_at
        slot["booking_in_use"] = None
        slot["status"] = "Reserved"
        slot["updated_at"] = now
        return slot

    slot = db.reference(f"slots/{slot_id}").transaction(fn)
    if out.get("superseded"):
        set_booking_status(out["superseded"], "expired", {"active"})
    after_change(slot)
    return slot


def release_reservation(slot_id: str, booking_id: str) -> None:
    def fn(slot):
        if not slot:
            raise NotFound("Slot not found")
        if slot.get("booking_id") == booking_id and not slot.get("booking_in_use"):
            clear_reservation(slot)
            slot["status"] = derive_status(slot)
            slot["updated_at"] = now_ms()
        return slot

    try:
        slot = db.reference(f"slots/{slot_id}").transaction(fn)
    except NotFound:
        return
    after_change(slot)
