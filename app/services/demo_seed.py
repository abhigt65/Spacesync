"""Non-destructive initializer for the built-in MALL-01 demo facility."""
import re

from firebase_admin import db

from .common import now_ms
from .navigation import DEMO_NAVIGATION_LAYOUT

ZONES = (("A", "Ground Floor"), ("B", "Level 1"), ("C", "Level 2"))
SLOTS_PER_ZONE = 12


def seed_demo_facility() -> dict:
    facility_ref = db.reference("facilities/MALL-01")
    def ensure_facility(current):
        if not current:
            return {
                "facility_id": "MALL-01", "name": "Spacesync Demo Facility",
                "is_demo": True, "navigation_layout": DEMO_NAVIGATION_LAYOUT,
                "created_at": now_ms(),
            }
        if current.get("is_demo") and not current.get("navigation_layout"):
            return {**current, "navigation_layout": DEMO_NAVIGATION_LAYOUT}
        return current

    facility_ref.transaction(ensure_facility)

    existing = db.reference("slots").get() or {}
    existing_for_facility = [slot for slot in existing.values()
                             if isinstance(slot, dict) and slot.get("facility_id") == "MALL-01"]
    if existing_for_facility:
        for slot in existing_for_facility:
            if not slot.get("is_demo"):
                continue
            match = re.search(r"(\d+)$", str(slot.get("slot_id", "")))
            if not match:
                continue
            number = int(match.group(1))

            def add_layout_coordinates(current):
                if not current or not current.get("is_demo"):
                    return current
                return {
                    **current,
                    "row": current.get("row") if current.get("row") is not None else (number - 1) // 6,
                    "column": current.get("column") if current.get("column") is not None else (number - 1) % 6,
                }

            db.reference(f"slots/{slot['slot_id']}").transaction(add_layout_coordinates)
        return {"created": 0, "skipped": len(existing_for_facility), "reason": "facility_already_has_slots"}

    now = now_ms()
    records = {}
    for zone, floor in ZONES:
        for number in range(1, SLOTS_PER_ZONE + 1):
            slot_id = f"{zone}-{number:02d}"
            records[slot_id] = {
                "slot_id": slot_id,
                "facility_id": "MALL-01",
                "zone": zone,
                "floor": floor,
                "row": (number - 1) // 6,
                "column": (number - 1) % 6,
                "physical_status": "available",
                "status": "Available",
                "created_at": now,
                "updated_at": now,
                "is_demo": True,
            }

    def add_only_if_empty(current):
        current = current or {}
        if any(isinstance(slot, dict) and slot.get("facility_id") == "MALL-01"
               for slot in current.values()):
            return current
        return {**records, **current}

    result = db.reference("slots").transaction(add_only_if_empty) or {}
    created = sum(1 for key in records if key in result and result[key] == records[key])

    # Public reads have no vehicle, guest, or booking identifiers.
    projection = {
        slot_id: {
            "slot_id": slot["slot_id"],
            "facility_id": slot["facility_id"],
            "zone": slot["zone"],
            "floor": slot.get("floor"),
            "row": slot.get("row"),
            "column": slot.get("column"),
            "status": "Available" if slot.get("physical_status") == "available" else "Unknown",
            "is_demo": bool(slot.get("is_demo", False)),
            "reserved_until": None,
            "updated_at": slot.get("updated_at", now),
        }
        for slot_id, slot in result.items()
        if isinstance(slot, dict) and slot.get("facility_id") == "MALL-01"
    }

    def add_public_only_if_empty(current):
        if current:
            return {**projection, **current}
        return projection

    db.reference("public_slots").transaction(add_public_only_if_empty)
    return {"created": created, "skipped": len(records) - created, "reason": "initialized"}
