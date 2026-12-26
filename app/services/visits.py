"""Automatic parking flow: entrance -> allocation -> QR -> inner camera/sensor -> exit.

Cameras and sensors only report observations; this service decides what changes.
A visit keeps three separate locations:
  assigned_slot_id          chosen by the allocator
  actual_slot_id            where the car was seen (stable observations)
  verified_occupied_slot_id actual slot that an occupancy sensor also confirms

Slot claims are Firebase transactions. Event processing is additionally serialised
with a process lock, so run ONE backend instance for camera/sensor ingestion.
"""
import hashlib
import secrets
from threading import RLock

from firebase_admin import db

from ..config import get_settings
from ..errors import AppError, Conflict, NotFound
from . import navigation, slots as slot_svc
from .common import clean, new_id, now_ms, query_child

LOCK = RLock()
OPEN = ("needs_review", "waiting_for_slot", "allocated", "parked", "exiting")
RESERVE_MS = 24 * 3600 * 1000  # held until the car parks or an operator cancels


# ---------- records ----------
def get(visit_id: str) -> dict:
    visit = db.reference(f"visits/{visit_id}").get()
    if not visit:
        raise NotFound("Parking session not found")
    return visit


def save(visit: dict) -> dict:
    visit["updated_at"] = now_ms()
    db.reference(f"visits/{visit['visit_id']}").set(clean(visit))
    return visit


def facility_visits(facility_id: str) -> list[dict]:
    found = query_child("visits", "facility_id", facility_id)
    return sorted(found.values(), key=lambda v: v.get("entry_time", 0), reverse=True)


def log(facility_id: str, kind: str, text: str, visit: dict | None = None, slot_id: str | None = None) -> None:
    """`text` is public, so it must never contain a registration number."""
    db.reference(f"activity_log/{new_id('EV')}").set(clean({
        "facility_id": facility_id, "kind": kind, "text": text, "slot_id": slot_id,
        "visit_id": (visit or {}).get("visit_id"), "at": now_ms()}))


def _once(event_id: str) -> dict | None:
    return db.reference(f"detection_events/{event_id}").get()


def _remember(event_id: str, kind: str, result: dict) -> dict:
    # the QR token is a secret: a replayed entry event never returns it again
    stored = {k: v for k, v in result.items() if k != "qr_token"}
    db.reference(f"detection_events/{event_id}").set({"kind": kind, "at": now_ms(), "result": stored})
    return result


def _open_visit_for_plate(plate: str) -> dict | None:
    visit_id = db.reference(f"open_visits/{plate}").get()
    visit = db.reference(f"visits/{visit_id}").get() if visit_id else None
    return visit if visit and visit.get("status") in OPEN else None


# ---------- QR ----------
def _issue_qr(visit: dict) -> str:
    if visit.get("qr_hash"):
        db.reference(f"qr_sessions/{visit['qr_hash']}").delete()
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    visit["qr_hash"] = digest
    db.reference(f"qr_sessions/{digest}").set(
        {"visit_id": visit["visit_id"], "expires_at": now_ms() + RESERVE_MS * 7})
    return token


def visit_for_token(token: str) -> dict:
    digest = hashlib.sha256(token.encode()).hexdigest()
    record = db.reference(f"qr_sessions/{digest}").get()
    if not record or record.get("expires_at", 0) <= now_ms():
        raise NotFound("This parking QR code is invalid or has expired")
    return get(record["visit_id"])


def reissue_qr(visit_id: str) -> dict:
    with LOCK:
        visit = get(visit_id)
        if visit["status"] not in OPEN:
            raise Conflict("This parking session has ended", code="session_ended")
        token = _issue_qr(visit)
        save(visit)
        return {"visit": view(visit), "qr_token": token}


# ---------- allocation ----------
def _ordered_free_slots(facility_id: str) -> list[tuple[dict, dict | None]]:
    layout = navigation.get_facility_layout(facility_id)
    free = []
    for slot in slot_svc.list_slots(facility_id=facility_id):
        route = navigation.route_to_slot(slot, layout)
        if slot["status"] == "Available" and route:
            free.append((slot, route))
    return sorted(free, key=lambda item: (item[1]["distance_units"], item[0]["slot_id"]))


def _allocate(visit: dict, slot_id: str | None = None, method: str = "auto") -> dict:
    candidates = _ordered_free_slots(visit["facility_id"])
    if slot_id:
        candidates = [c for c in candidates if c[0]["slot_id"] == slot_id]
        if not candidates:
            raise Conflict("That slot is not available", code="slot_unavailable")
    for slot, route in candidates:
        try:
            slot_svc.reserve_slot(slot["slot_id"], visit["visit_id"], now_ms() + RESERVE_MS)
        except Conflict:
            continue  # another car won it; try the next nearest
        visit.update(status="allocated", assigned_slot_id=slot["slot_id"], allocated_at=now_ms(),
                     allocation_method=method, navigation_route=route)
        log(visit["facility_id"], "allocated", f"Slot {slot['slot_id']} assigned", visit, slot["slot_id"])
        return visit
    visit["status"] = "waiting_for_slot"
    return visit


def entry(*, event_id: str, facility_id: str, camera_id: str, registration_number: str,
          confidence: float, vehicle_type: str = "car", is_test: bool = False) -> dict:
    with LOCK:
        previous = _once(event_id)
        if previous:
            return {**previous["result"], "duplicate": True}
        if not db.reference(f"facilities/{facility_id}").get():
            raise NotFound("Facility not found")
        existing = _open_visit_for_plate(registration_number)
        if existing:
            return _remember(event_id, "entry", {"visit": view(existing), "duplicate": True})
        visit = {
            "visit_id": new_id("VS"), "facility_id": facility_id, "camera_id": camera_id,
            "registration_number": registration_number, "vehicle_type": vehicle_type,
            "confidence": confidence, "entry_time": now_ms(), "status": "needs_review",
            "is_test": is_test,
        }
        token = None
        if confidence >= get_settings().plate_recognition_min_confidence:
            _allocate(visit)
            token = _issue_qr(visit)
        save(visit)
        db.reference(f"open_visits/{registration_number}").set(visit["visit_id"])
        log(facility_id, "entry", "Vehicle detected at the entrance" if token
            else "Entrance plate reading needs verification", visit)
        result = {"visit": view(visit), "duplicate": False}
        if token:
            result["qr_token"] = token
        return _remember(event_id, "entry", result)


def confirm(visit_id: str, registration_number: str) -> dict:
    with LOCK:
        visit = get(visit_id)
        if visit["status"] != "needs_review":
            raise Conflict("This session does not need verification", code="not_in_review")
        other = _open_visit_for_plate(registration_number)
        if other and other["visit_id"] != visit_id:
            raise Conflict("That vehicle already has an open session", code="active_session")
        old = visit["registration_number"]
        if db.reference(f"open_visits/{old}").get() == visit_id:
            db.reference(f"open_visits/{old}").delete()
        visit.update(registration_number=registration_number, verified_by_operator=True)
        db.reference(f"open_visits/{registration_number}").set(visit_id)
        _allocate(visit)
        token = _issue_qr(visit)
        save(visit)
        return {"visit": view(visit), "qr_token": token}


def manual_allocate(visit_id: str, slot_id: str | None) -> dict:
    with LOCK:
        visit = get(visit_id)
        if visit["status"] not in ("waiting_for_slot", "allocated"):
            raise Conflict("Only a car that has not parked yet can be allocated", code="not_allocatable")
        old = visit.get("assigned_slot_id")
        if old:
            slot_svc.release_reservation(old, visit_id)
            visit["assigned_slot_id"] = None
        _allocate(visit, slot_id, "manual")
        return view(save(visit))


def cancel(visit_id: str) -> dict:
    with LOCK:
        visit = get(visit_id)
        if visit["status"] not in ("needs_review", "waiting_for_slot", "allocated"):
            raise Conflict("A parked car is closed by exit detection", code="not_cancellable")
        if visit.get("assigned_slot_id"):
            slot_svc.release_reservation(visit["assigned_slot_id"], visit_id)
        return view(_close(visit, "cancelled"))


def _close(visit: dict, status: str) -> dict:
    visit.update(status=status, exit_time=now_ms())
    if visit.get("qr_hash"):
        db.reference(f"qr_sessions/{visit['qr_hash']}").delete()
        visit["qr_hash"] = None
    ref = db.reference(f"open_visits/{visit['registration_number']}")
    if ref.get() == visit["visit_id"]:
        ref.delete()
    log(visit["facility_id"], status,
        "Vehicle left the facility" if status == "completed" else "Parking session cancelled",
        visit, visit.get("actual_slot_id"))
    return save(visit)


# ---------- inner camera + occupancy sensors ----------
def _get_slot(facility_id: str, slot_id: str) -> dict:
    slot = slot_svc.get_slot(slot_id)
    if slot.get("facility_id") != facility_id:
        raise NotFound("Slot not found in this facility")
    return slot


def _streak(path: str, value: str, extra: dict | None = None) -> int:
    """Count consecutive identical observations. A gap or a change restarts it."""
    ref = db.reference(path)
    prev = ref.get() or {}
    now = now_ms()
    fresh = now - prev.get("at", 0) <= get_settings().camera_timeout_seconds * 1000
    count = prev.get("count", 0) + 1 if fresh and prev.get("value") == value else 1
    ref.set({"value": value, "count": count, "at": now, **(extra or {})})
    return count


def _sensor_says(facility_id: str, slot_id: str) -> str | None:
    """'occupied' / 'empty' from a live, stable sensor; None if there is no such sensor."""
    s = db.reference(f"sensors/{facility_id}/{slot_id}").get()
    s_cfg = get_settings()
    if (not s or now_ms() - s.get("at", 0) > s_cfg.camera_timeout_seconds * 1000
            or s.get("count", 0) < s_cfg.sensor_stable_readings):
        return None
    return s["value"]


def _set_slot(slot_id: str, **changes) -> None:
    def fn(slot):
        if not slot:
            raise NotFound("Slot not found")
        slot.update(changes)
        slot["status"] = slot_svc.derive_status(slot)
        slot["updated_at"] = now_ms()
        return slot

    slot_svc.after_change(db.reference(f"slots/{slot_id}").transaction(fn))


def _is_filled(facility_id: str, slot_id: str) -> bool:
    sensor = _sensor_says(facility_id, slot_id)
    if sensor:
        return sensor == "occupied"
    seen = db.reference(f"camera_streaks/{facility_id}/{slot_id}").get() or {}
    return (str(seen.get("value", "")).startswith("occupied")
            and seen.get("count", 0) >= get_settings().sensor_stable_readings
            and now_ms() - seen.get("at", 0) <= get_settings().camera_timeout_seconds * 1000)


def _is_empty(facility_id: str, slot_id: str) -> bool:
    sensor = _sensor_says(facility_id, slot_id)
    if sensor:
        return sensor == "empty"
    seen = db.reference(f"camera_streaks/{facility_id}/{slot_id}").get() or {}
    return (seen.get("value") == "empty"
            and seen.get("count", 0) >= get_settings().sensor_stable_readings
            and now_ms() - seen.get("at", 0) <= get_settings().camera_timeout_seconds * 1000)


def _release_slot(facility_id: str, slot_id: str, visit_id: str) -> None:
    slot = _get_slot(facility_id, slot_id)
    changes = {}
    if slot.get("booking_id") == visit_id:
        changes.update({k: None for k in slot_svc.RESERVATION_KEYS})
    if slot.get("session_id") == visit_id:
        changes["session_id"] = None
    if changes:
        _set_slot(slot_id, physical_status="available", needs_verification=None,
                  occupancy_source="camera", **changes)


def _park(visit: dict, slot_id: str, *, verified: bool, inferred: bool = False) -> None:
    facility = visit["facility_id"]
    assigned, previous = visit.get("assigned_slot_id"), visit.get("actual_slot_id")
    slot = _get_slot(facility, slot_id)
    holder = slot.get("session_id")
    if holder and holder != visit["visit_id"]:
        _set_slot(slot_id, needs_verification=True)
        log(facility, "conflict", f"Two vehicles reported in {slot_id}; verification required", visit, slot_id)
        return
    displaced = slot.get("booking_id") if slot.get("booking_id") != visit["visit_id"] else None
    mismatch = bool(assigned and assigned != slot_id)
    changed = previous != slot_id
    _set_slot(slot_id, physical_status="occupied", occupancy_source="camera", session_id=visit["visit_id"],
              booking_id=visit["visit_id"], booking_in_use=True, reserved_until=None,
              needs_verification=True if (mismatch or inferred) else None)
    if previous and previous != slot_id and _is_empty(facility, previous):
        _release_slot(facility, previous, visit["visit_id"])
    visit.update(status="parked", actual_slot_id=slot_id, parked_at=visit.get("parked_at") or now_ms(),
                 verified_occupied_slot_id=slot_id if verified else None,
                 association="inferred" if inferred else "plate",
                 mismatch=mismatch,
                 navigation_route=navigation.route_to_slot(slot, navigation.get_facility_layout(facility)))
    if changed:
        log(facility, "mismatch" if mismatch else "parked",
            f"Vehicle assigned to {assigned} parked in {slot_id}" if mismatch else f"Vehicle parked in {slot_id}",
            visit, slot_id)
    # the assigned slot is freed only once it is verifiably empty
    if mismatch and _is_empty(facility, assigned):
        _release_slot(facility, assigned, visit["visit_id"])
    save(visit)
    if displaced:  # this car took a slot held for somebody else: give them another one
        other = db.reference(f"visits/{displaced}").get()
        if other and other.get("status") == "allocated":
            other["assigned_slot_id"] = None
            _allocate(other)
            save(other)


def _reconcile(facility_id: str, slot_id: str) -> None:
    """Re-check everything that depends on whether this slot is empty or filled."""
    sensor = _sensor_says(facility_id, slot_id)
    empty = _is_empty(facility_id, slot_id)
    slot = _get_slot(facility_id, slot_id)
    holder_id = slot.get("session_id") or slot.get("booking_id")
    holder = db.reference(f"visits/{holder_id}").get() if holder_id else None
    visits_here = [v for v in facility_visits(facility_id) if v.get("status") in OPEN]

    if empty:
        for v in visits_here:
            if v.get("assigned_slot_id") == slot_id and v.get("actual_slot_id") not in (None, slot_id):
                _release_slot(facility_id, slot_id, v["visit_id"])
        if holder and holder.get("actual_slot_id") == slot_id and holder["status"] in ("parked", "exiting"):
            _set_slot(slot_id, physical_status="available", occupancy_source="camera")
            _try_complete(holder)
        elif not holder:
            _set_slot(slot_id, physical_status="available", occupancy_source="camera", needs_verification=None)
        return

    if not _is_filled(facility_id, slot_id):
        return
    if holder and holder.get("actual_slot_id") == slot_id:
        if sensor == "occupied" and holder.get("verified_occupied_slot_id") != slot_id:
            holder["verified_occupied_slot_id"] = slot_id
            save(holder)
        return
    if slot.get("session_id"):
        return
    # A car is there but no plate was read (normal for an overhead camera).
    waiting = [v for v in visits_here if v.get("status") == "allocated"]
    if len(waiting) == 1:
        _park(waiting[0], slot_id, verified=sensor == "occupied", inferred=True)
    else:
        _set_slot(slot_id, physical_status="occupied", occupancy_source="sensor" if sensor else "camera",
                  needs_verification=True)
        log(facility_id, "unidentified", f"Unidentified vehicle in {slot_id}", slot_id=slot_id)


def sensor_reading(*, facility_id: str, slot_id: str, occupied: bool) -> dict:
    with LOCK:
        _get_slot(facility_id, slot_id)
        count = _streak(f"sensors/{facility_id}/{slot_id}", "occupied" if occupied else "empty")
        stable = count >= get_settings().sensor_stable_readings
        if stable:
            _reconcile(facility_id, slot_id)
        return {"stable": stable, "readings": count, "slot_id": slot_id}


def observation(*, facility_id: str, slot_id: str, occupied: bool, confidence: float,
                registration_number: str | None = None) -> dict:
    """One inner-camera observation of one slot."""
    with LOCK:
        _get_slot(facility_id, slot_id)
        s = get_settings()
        if confidence < s.detection_min_confidence:
            return {"accepted": False, "reason": "low_confidence"}
        plate = registration_number if occupied else None
        value = ("occupied" if occupied else "empty") + (f":{plate}" if plate else "")
        count = _streak(f"camera_streaks/{facility_id}/{slot_id}", value)
        if count < s.sensor_stable_readings:
            return {"accepted": True, "stable": False, "readings": count}
        sensor = _sensor_says(facility_id, slot_id)
        if sensor and (sensor == "occupied") != occupied:
            _set_slot(slot_id, needs_verification=True)
            return {"accepted": True, "stable": True, "conflict": "camera_sensor_disagree"}
        if plate:
            visit = _open_visit_for_plate(plate)
            if not visit or visit["facility_id"] != facility_id or visit["status"] == "needs_review":
                _set_slot(slot_id, needs_verification=True)
                return {"accepted": True, "stable": True, "conflict": "no_open_session"}
            if visit.get("actual_slot_id") != slot_id or visit.get("association") != "plate":
                _park(visit, slot_id, verified=sensor == "occupied")
        else:
            _reconcile(facility_id, slot_id)
        return {"accepted": True, "stable": True}


# ---------- exit ----------
def _try_complete(visit: dict) -> bool:
    """Needs BOTH the exit camera and a verified-empty slot."""
    if not visit.get("exit_seen_at"):
        return False
    slot_id = visit.get("actual_slot_id")
    if slot_id:
        if not _is_empty(visit["facility_id"], slot_id):
            return False
        _release_slot(visit["facility_id"], slot_id, visit["visit_id"])
    assigned = visit.get("assigned_slot_id")
    if assigned and assigned != slot_id:
        if not slot_id:  # never seen parked
            slot_svc.release_reservation(assigned, visit["visit_id"])
        elif _is_empty(visit["facility_id"], assigned):
            _release_slot(visit["facility_id"], assigned, visit["visit_id"])
    _close(visit, "completed")
    return True


def exit_detection(*, event_id: str, facility_id: str, registration_number: str, confidence: float) -> dict:
    with LOCK:
        previous = _once(event_id)
        if previous:
            return {**previous["result"], "duplicate": True}
        visit = _open_visit_for_plate(registration_number)
        if confidence < get_settings().plate_recognition_min_confidence or not visit \
                or visit["facility_id"] != facility_id:
            log(facility_id, "exit_review", "Exit plate reading needs verification")
            return _remember(event_id, "exit", {"matched": False, "completed": False})
        visit["exit_seen_at"] = now_ms()
        if visit["status"] == "parked":
            visit["status"] = "exiting"
        save(visit)
        completed = _try_complete(visit)
        if not completed:
            log(facility_id, "exit_pending", "Exit seen; waiting for the slot to be verified empty", visit)
        return _remember(event_id, "exit", {"matched": True, "completed": completed, "visit": view(get(visit["visit_id"]))})


# ---------- output ----------
def view(visit: dict) -> dict:
    """What the driver (QR holder) and operator may see. No hashes."""
    keys = ("visit_id", "facility_id", "registration_number", "vehicle_type", "status", "confidence",
            "entry_time", "exit_time", "parked_at", "assigned_slot_id", "actual_slot_id",
            "verified_occupied_slot_id", "allocation_method", "allocated_at", "association",
            "mismatch", "navigation_route", "is_test")
    out = {k: visit.get(k) for k in keys}
    location = visit.get("actual_slot_id") or visit.get("assigned_slot_id")
    out["location_slot_id"] = location
    if location:
        slot = db.reference(f"slots/{location}").get() or {}
        out["zone"], out["floor"] = slot.get("zone"), slot.get("floor")
    return out


def site_status(facility_id: str) -> dict:
    """Public, plate-free snapshot with real device connectivity."""
    limit, now = get_settings().camera_timeout_seconds * 1000, now_ms()
    cameras = [{"camera_id": c["camera_id"], "name": c.get("name"), "role": c.get("role"),
                "connected": c.get("status") == "online" and now - (c.get("last_heartbeat") or 0) <= limit}
               for c in (db.reference("cameras").get() or {}).values() if c.get("facility_id") == facility_id]
    sensors = db.reference(f"sensors/{facility_id}").get() or {}
    events = query_child("activity_log", "facility_id", facility_id)
    activity = sorted(events.values(), key=lambda e: e["at"], reverse=True)[:100]
    open_visits = [v for v in facility_visits(facility_id) if v.get("status") in OPEN]
    return {
        "facility_id": facility_id,
        "slots": slot_svc.list_slots(facility_id=facility_id),
        "active_vehicles": len(open_visits),
        "cameras": cameras,
        "sensors_connected": sum(1 for s in sensors.values() if now - s.get("at", 0) <= limit),
        "activity": [{k: e.get(k) for k in ("kind", "text", "slot_id", "at")} for e in activity],
    }
