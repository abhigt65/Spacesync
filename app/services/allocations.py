"""Authenticated automatic and manual allocation over existing bookings."""
import hashlib
import uuid

from firebase_admin import db

from ..errors import AppError, Conflict, NotFound
from ..models import AllocationCreate, BookingCreate, VehicleCreate
from ..security import CurrentUser
from . import bookings, navigation, slots, vehicles
from .common import now_ms, query_child

LOCK_MS = 120_000


def _vehicle_for_user(user: CurrentUser, registration_number: str, vehicle_type) -> dict:
    vehicle_id = db.reference(f"vehicle_by_reg/{registration_number}").get()
    if vehicle_id:
        try:
            vehicle = vehicles.get_vehicle(vehicle_id)
        except NotFound as exc:
            raise AppError("Vehicle registry is temporarily inconsistent", status_code=503,
                           code="vehicle_registry_unavailable") from exc
        if vehicle.get("owner_uid") != user.uid:
            raise Conflict("This vehicle number is already linked to another account",
                           code="vehicle_account_mismatch")
        return vehicle
    try:
        return vehicles.register_vehicle(
            user,
            VehicleCreate(registration_number=registration_number, vehicle_type=vehicle_type),
        )
    except Conflict:
        vehicle_id = db.reference(f"vehicle_by_reg/{registration_number}").get()
        if vehicle_id:
            vehicle = vehicles.get_vehicle(vehicle_id)
            if vehicle.get("owner_uid") == user.uid:
                return vehicle
        raise


def _active_allocation(user_id: str, vehicle_id: str) -> dict | None:
    mine = query_child("bookings", "user_id", user_id)
    now = now_ms()
    active_methods = {"qr", "auto", "manual"}
    matches = [b for b in mine.values()
               if b.get("vehicle_id") == vehicle_id
               and b.get("allocation_method") in active_methods
               and (b.get("status") == "in_use"
                    or (b.get("status") == "active" and b.get("expires_at", 0) > now))]
    return max(matches, key=lambda b: b.get("created_at", 0)) if matches else None


def _allocation_lock(user_id: str, token: str):
    key = hashlib.sha256(user_id.encode("utf-8")).hexdigest()
    ref = db.reference(f"allocation_locks/{key}")
    state = {"busy": False}

    def claim(cur):
        state["busy"] = bool(cur and cur.get("expires_at", 0) > now_ms())
        return cur if state["busy"] else {"token": token, "expires_at": now_ms() + LOCK_MS}

    ref.transaction(claim)
    return ref, state["busy"]


def _release_lock(ref, token: str) -> None:
    def release(cur):
        # Firebase Admin's transaction endpoint rejects None as a transaction
        # result. Keep a neutral, expired value instead; the next claimant can
        # replace it atomically, and a stale releaser cannot remove a new lock.
        return {"token": "", "expires_at": 0} if cur and cur.get("token") == token else cur

    ref.transaction(release)


def _ordered_available(facility_id: str) -> tuple[list[dict], bool]:
    reachable = []
    available = [slot for slot in slots.list_slots(facility_id=facility_id)
                 if str(slot.get("status", "")).lower() == "available"]
    layout = navigation.get_facility_layout(facility_id)
    for slot in available:
        route = navigation.route_to_slot(slot, layout)
        if route:
            reachable.append((route["distance_units"], slot["slot_id"], slot, route))
    reachable.sort(key=lambda item: (item[0], item[1]))
    return [{**slot, "navigation_route": route} for _, _, slot, route in reachable], bool(available)


def _shape(record: dict) -> dict:
    vehicle_id = record.get("vehicle_id")
    vehicle = vehicles.get_vehicle(vehicle_id) if vehicle_id else None
    guest_session_id = record.get("guest_session_id")
    if not guest_session_id and str(record.get("user_id", "")).startswith("guest_"):
        guest_session_id = record["user_id"][6:]
    route = record.get("navigation_route")
    if not route and record.get("facility_id"):
        route = navigation.route_to_slot(
            record, navigation.get_facility_layout(record["facility_id"])
        )
    return {
        **record,
        "registration_number": record.get("registration_number") or (vehicle or {}).get("registration_number", ""),
        "vehicle_type": record.get("vehicle_type") or (vehicle or {}).get("vehicle_type", "car"),
        "guest_session_id": guest_session_id,
        "navigation_route": route,
    }


def allocate(user: CurrentUser, request: AllocationCreate) -> dict:
    vehicle = _vehicle_for_user(user, request.registration_number, request.vehicle_type)
    token = uuid.uuid4().hex
    lock_ref, busy = _allocation_lock(user.uid, token)
    if busy:
        raise Conflict("Your parking allocation is already being processed", code="allocation_in_progress")
    try:
        existing = _active_allocation(user.uid, vehicle["vehicle_id"])
        if existing:
            if request.slot_id and request.slot_id != existing.get("slot_id"):
                raise Conflict("This vehicle already has an active parking allocation. Cancel it before selecting another slot.",
                               code="active_allocation_exists")
            return _shape(existing)

        if request.slot_id:
            facility_slots = slots.list_slots(facility_id=request.facility_id)
            candidate = next((s for s in facility_slots if s["slot_id"] == request.slot_id), None)
            if not candidate:
                raise NotFound("Slot not found in this facility")
            if candidate["status"] != "Available":
                raise Conflict(f"Slot is not available (currently {candidate['status']})",
                               code="slot_unavailable")
            layout = navigation.get_facility_layout(request.facility_id)
            route = navigation.route_to_slot(candidate, layout)
            if not route:
                raise Conflict("A route to this slot is not configured in the parking layout.",
                               code="slot_not_routable")
            candidate["navigation_route"] = route
            candidates = [candidate]
            method = "manual"
        else:
            candidates, available_slots_exist = _ordered_available(request.facility_id)
            method = "auto"
        if not candidates:
            if not request.slot_id and available_slots_exist:
                raise Conflict("Available slots exist, but no connected indoor route is configured.",
                               code="navigation_unavailable")
            raise Conflict("Sorry, no parking slots are currently available.", code="parking_full")

        for candidate in candidates:
            try:
                record = bookings.create_booking(
                    user,
                    BookingCreate(slot_id=candidate["slot_id"], vehicle_id=vehicle["vehicle_id"]),
                    allocation={
                        "allocation_method": method,
                        "registration_number": vehicle["registration_number"],
                        "vehicle_type": vehicle.get("vehicle_type", request.vehicle_type.value),
                        "guest_session_id": user.uid[6:] if user.uid.startswith("guest_") else None,
                        "navigation_route": candidate["navigation_route"],
                    },
                )
                return _shape(record)
            except Conflict as exc:
                if exc.code != "slot_unavailable" or method == "manual":
                    raise

        raise Conflict("Sorry, no parking slots are currently available.", code="parking_full")
    finally:
        _release_lock(lock_ref, token)


def my_allocations(user: CurrentUser) -> list[dict]:
    mine = query_child("bookings", "user_id", user.uid)
    now = now_ms()
    methods = {"qr", "auto", "manual"}
    active = [b for b in mine.values()
              if b.get("allocation_method") in methods
              and (b.get("status") == "in_use"
                   or (b.get("status") == "active" and b.get("expires_at", 0) > now))]
    active.sort(key=lambda b: b.get("created_at", 0), reverse=True)
    return [_shape(b) for b in active]


def release(user: CurrentUser, booking_id: str) -> dict:
    booking = bookings.get_booking(user, booking_id)
    if booking.get("allocation_method") not in {"qr", "auto", "manual"}:
        raise NotFound("Allocation not found")
    if booking.get("status") == "active":
        return _shape(bookings.cancel_booking(user, booking_id))
    vehicle_id = booking.get("vehicle_id")
    session_id = db.reference(f"active_sessions/{vehicle_id}").get() if vehicle_id else None
    if booking.get("status") == "in_use" and session_id:
        vehicles.unpark_vehicle(user, vehicle_id)
        return _shape(db.reference(f"bookings/{booking_id}").get())
    raise Conflict("The parking sensor must confirm the vehicle has left this slot",
                   code="departure_not_confirmed")
