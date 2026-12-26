from typing import Optional

from firebase_admin import db

from ..errors import Conflict, NotFound
from ..models import VehicleCreate
from ..security import CurrentUser
from . import navigation, slots as slot_svc
from .common import clean, new_id, now_ms, query_child


def get_vehicle(vehicle_id: str) -> dict:
    v = db.reference(f"vehicles/{vehicle_id}").get()
    if not v:
        raise NotFound("Vehicle not found")
    return v


def get_authorized(user: CurrentUser, vehicle_id: str) -> dict:
    v = get_vehicle(vehicle_id)
    if v["owner_uid"] != user.uid and not user.is_admin:
        raise NotFound("Vehicle not found")  # 404, not 403: don't reveal other users' vehicles
    return v


def register_vehicle(user: CurrentUser, req: VehicleCreate) -> dict:
    vid = new_id("VH")

    def claim(cur):
        if cur:
            raise Conflict("This registration number is already registered", code="vehicle_exists")
        return vid

    db.reference(f"vehicle_by_reg/{req.registration_number}").transaction(claim)
    rec = {"vehicle_id": vid, "owner_uid": user.uid,
           "registration_number": req.registration_number,
           "vehicle_type": req.vehicle_type.value, "created_at": now_ms()}
    try:
        db.reference(f"vehicles/{vid}").set(rec)
    except Exception:
        db.reference(f"vehicle_by_reg/{req.registration_number}").delete()
        raise
    return rec


def list_vehicles(user: CurrentUser) -> list[dict]:
    snap = query_child("vehicles", "owner_uid", user.uid)
    return sorted(snap.values(), key=lambda v: v["created_at"])


def delete_vehicle(user: CurrentUser, vehicle_id: str) -> None:
    v = get_authorized(user, vehicle_id)
    if db.reference(f"active_sessions/{vehicle_id}").get():
        raise Conflict("Vehicle is currently parked", code="vehicle_parked")
    db.reference(f"vehicles/{vehicle_id}").delete()
    db.reference(f"vehicle_by_reg/{v['registration_number']}").delete()


def park_vehicle(user: CurrentUser, vehicle_id: str, slot_id: str) -> dict:
    vehicle = get_authorized(user, vehicle_id)
    pre = db.reference(f"slots/{slot_id}").get()
    if not pre:
        raise NotFound("Slot not found")
    now = now_ms()

    # a live reservation may only be used by its owner
    expected_bid = pre.get("booking_id") if slot_svc.reservation_valid(pre, now) else None
    if expected_bid:
        b = db.reference(f"bookings/{expected_bid}").get()
        if not b or b.get("user_id") != vehicle["owner_uid"]:
            raise Conflict("Slot is reserved by another user", code="slot_reserved")

    sid = new_id("PS")

    def claim(cur):
        if cur:
            raise Conflict("Vehicle is already parked", code="already_parked")
        return sid

    db.reference(f"active_sessions/{vehicle_id}").transaction(claim)
    session = {"session_id": sid, "vehicle_id": vehicle_id, "owner_uid": vehicle["owner_uid"],
               "registration_number": vehicle["registration_number"], "slot_id": slot_id,
               "facility_id": pre["facility_id"], "zone": pre["zone"], "floor": pre.get("floor"),
               "row": pre.get("row"), "column": pre.get("column"),
               "entry_time": now, "status": "active"}
    out: dict = {}

    def fn(slot):
        out.clear()
        if not slot:
            raise NotFound("Slot not found")
        n = now_ms()
        if slot.get("session_id"):
            raise Conflict("Slot is already occupied by another vehicle", code="slot_occupied")
        cur_bid = slot.get("booking_id")
        live = slot_svc.reservation_valid(slot, n)
        if live and cur_bid != expected_bid:
            raise Conflict("Slot reservation changed; please retry", code="slot_changed")
        if live:
            if not slot.get("booking_in_use"):
                slot["booking_in_use"] = True
                out["booking_in_use"] = cur_bid
        elif cur_bid:
            out["booking_expired"] = cur_bid
            slot_svc.clear_reservation(slot)
        slot["session_id"] = sid
        if slot.get("physical_status") != "occupied":
            slot["physical_status"] = "occupied"
            slot["occupancy_source"] = "manual"
        slot["status"] = "Occupied"
        slot["updated_at"] = n
        return slot

    try:
        db.reference(f"parking_sessions/{sid}").set(session)
        slot = db.reference(f"slots/{slot_id}").transaction(fn)
    except Exception:
        db.reference(f"parking_sessions/{sid}").delete()
        db.reference(f"active_sessions/{vehicle_id}").delete()
        raise
    slot_svc.run_side_effects(out)
    slot_svc.after_change(slot)
    return session


def unpark_vehicle(user: CurrentUser, vehicle_id: str) -> dict:
    get_authorized(user, vehicle_id)
    sid = db.reference(f"active_sessions/{vehicle_id}").get()
    session = db.reference(f"parking_sessions/{sid}").get() if sid else None
    if not session:
        if sid:
            db.reference(f"active_sessions/{vehicle_id}").delete()
        raise NotFound("Vehicle is not currently parked", code="not_parked")
    out: dict = {}

    def fn(slot):
        out.clear()
        if not slot:
            raise NotFound("Slot not found")
        if slot.get("session_id") == sid:
            slot["session_id"] = None
            if slot.get("occupancy_source") == "manual":   # no camera confirming the car is there
                slot["physical_status"] = "available"
                slot["occupancy_source"] = None
                if slot.get("booking_in_use"):
                    out["booking_complete"] = slot.get("booking_id")
                    slot_svc.clear_reservation(slot)
            slot["status"] = slot_svc.derive_status(slot)
            slot["updated_at"] = now_ms()
        return slot

    try:
        slot = db.reference(f"slots/{session['slot_id']}").transaction(fn)
        slot_svc.run_side_effects(out)
        slot_svc.after_change(slot)
    except NotFound:
        pass
    return slot_svc.close_session(sid) or session


def location_for(vehicle: dict) -> dict:
    base = {"vehicle_id": vehicle["vehicle_id"],
            "registration_number": vehicle["registration_number"],
            "vehicle_type": vehicle.get("vehicle_type"), "parked": False,
            "session_active": False}
    sid = db.reference(f"active_sessions/{vehicle['vehicle_id']}").get()
    s = db.reference(f"parking_sessions/{sid}").get() if sid else None
    if not s or s.get("status") != "active":
        return base
    route = navigation.route_to_slot(s, navigation.get_facility_layout(s["facility_id"]))
    return {**base, "parked": True, "session_active": True,
            "slot_id": s["slot_id"], "facility_id": s["facility_id"],
            "zone": s["zone"], "floor": s.get("floor"), "entry_time": s["entry_time"],
            "row": s.get("row"), "column": s.get("column"), "navigation_route": route}


def my_parked_vehicles(user: CurrentUser) -> list[dict]:
    return [loc for loc in (location_for(v) for v in list_vehicles(user)) if loc["parked"]]
