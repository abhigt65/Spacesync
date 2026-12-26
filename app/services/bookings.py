import hashlib
import uuid

from firebase_admin import db

from ..config import get_settings
from ..errors import AppError, Conflict, NotFound
from ..models import BookingCreate
from ..security import CurrentUser
from . import navigation, slots as slot_svc
from . import vehicles as vehicle_svc
from .common import clean, new_id, now_ms, query_child

BOOKING_LOCK_MS = 120_000


def _user_bookings(uid: str) -> dict:
    return query_child("bookings", "user_id", uid)


def _active_booking_lock(uid: str, token: str):
    """Serialize all booking creation paths for one user before checking the cap."""
    key = hashlib.sha256(uid.encode("utf-8")).hexdigest()
    ref = db.reference(f"booking_limit_locks/{key}")
    state = {"busy": False}

    def claim(current):
        state["busy"] = bool(current and current.get("expires_at", 0) > now_ms())
        return current if state["busy"] else {
            "token": token, "expires_at": now_ms() + BOOKING_LOCK_MS,
        }

    ref.transaction(claim)
    return ref, state["busy"]


def _release_active_booking_lock(ref, token: str) -> None:
    def release(current):
        return {"token": "", "expires_at": 0} if current and current.get("token") == token else current

    ref.transaction(release)


def _is_active_booking(booking: dict, now: int) -> bool:
    status = booking.get("status")
    return status == "in_use" or (status == "active" and booking.get("expires_at", 0) > now)


def active_booking_summary(user: CurrentUser) -> dict:
    now = now_ms()
    count = sum(1 for booking in _user_bookings(user.uid).values() if _is_active_booking(booking, now))
    return {"active_count": count, "active_limit": get_settings().max_active_bookings_per_user}


def _with_vehicle(booking: dict) -> dict:
    vehicle_id = booking.get("vehicle_id")
    vehicle = None
    if vehicle_id:
        try:
            vehicle = vehicle_svc.get_vehicle(vehicle_id)
        except NotFound:
            pass
    route = booking.get("navigation_route")
    if not route and booking.get("facility_id"):
        route = navigation.route_to_slot(booking, navigation.get_facility_layout(booking["facility_id"]))
    return {
        **booking,
        "registration_number": booking.get("registration_number") or (vehicle or {}).get("registration_number"),
        "vehicle_type": booking.get("vehicle_type") or (vehicle or {}).get("vehicle_type"),
        "navigation_route": route,
    }


def create_booking(user: CurrentUser, req: BookingCreate, *, allocation: dict | None = None) -> dict:
    s = get_settings()
    minutes = req.duration_minutes or s.booking_default_minutes
    if minutes > s.booking_max_minutes:
        raise AppError(f"duration_minutes cannot exceed {s.booking_max_minutes}",
                       status_code=422, code="invalid_duration")
    if req.vehicle_id:
        v = vehicle_svc.get_vehicle(req.vehicle_id)
        if v["owner_uid"] != user.uid:
            raise NotFound("Vehicle not found")

    token = uuid.uuid4().hex
    lock_ref, busy = _active_booking_lock(user.uid, token)
    if busy:
        raise Conflict("Your active booking count is being updated; please retry.",
                       code="booking_limit_check_in_progress")
    try:
        now = now_ms()
        active_count = sum(1 for booking in _user_bookings(user.uid).values()
                           if _is_active_booking(booking, now))
        if active_count >= s.max_active_bookings_per_user:
            raise Conflict(f"Active booking limit reached ({s.max_active_bookings_per_user})",
                           code="booking_limit")

        booking_id = new_id("BK")
        expires_at = now + minutes * 60_000

        # 1) win the slot atomically (raises 409 if another user already holds it)
        slot = slot_svc.reserve_slot(req.slot_id, booking_id, expires_at)

        # 2) persist the booking; roll the slot back on any failure
        record = clean({"booking_id": booking_id, "user_id": user.uid, "slot_id": req.slot_id,
                        "facility_id": slot["facility_id"], "zone": slot["zone"],
                        "floor": slot.get("floor"), "row": slot.get("row"),
                        "column": slot.get("column"), "vehicle_id": req.vehicle_id,
                        "status": "active", "created_at": now, "expires_at": expires_at,
                        **(allocation or {})})

        def create(cur):
            if cur:
                raise Conflict("Booking id collision, please retry")
            return record

        try:
            db.reference(f"bookings/{booking_id}").transaction(create)
        except Exception:
            slot_svc.release_reservation(req.slot_id, booking_id)
            raise
        return record
    finally:
        _release_active_booking_lock(lock_ref, token)


def get_booking(user: CurrentUser, booking_id: str) -> dict:
    b = db.reference(f"bookings/{booking_id}").get()
    if not b or (b["user_id"] != user.uid and not user.is_admin):
        raise NotFound("Booking not found")
    return _with_vehicle(b)


def list_bookings(user: CurrentUser, include_all: bool = False) -> list[dict]:
    if include_all and user.is_admin:
        snap = db.reference("bookings").get() or {}
    else:
        snap = _user_bookings(user.uid)
    return [_with_vehicle(b) for b in sorted(snap.values(), key=lambda b: b["created_at"], reverse=True)]


def _end_booking(booking: dict, new_status: str) -> bool:
    """Only an *active* booking can be cancelled/expired; the guard is atomic."""
    if not slot_svc.set_booking_status(booking["booking_id"], new_status, {"active"}):
        return False
    slot_svc.release_reservation(booking["slot_id"], booking["booking_id"])
    return True


def cancel_booking(user: CurrentUser, booking_id: str) -> dict:
    b = get_booking(user, booking_id)
    if not _end_booking(b, "cancelled"):
        raise Conflict("Only active bookings can be cancelled", code="not_cancellable")
    return db.reference(f"bookings/{booking_id}").get()


def release_expired_bookings() -> int:
    now, released = now_ms(), 0
    snap = query_child("bookings", "status", "active")
    for b in snap.values():
        if b.get("expires_at", 0) <= now and _end_booking(b, "expired"):
            released += 1
    return released
