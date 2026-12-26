"""Layout-based indoor routes for the three-zone virtual parking facility.

Coordinates are simulator layout units, not metres. Routes follow the driving
aisle and the outer ramp connector; they enter only the assigned parking bay.
"""
from math import hypot
import re

from firebase_admin import db

DEMO_NAVIGATION_LAYOUT = {
    "zone_order": ["A", "B", "C"],
    "entrance_zone": "A",
    "aisle_start_x": 14.0,
    "ramp_x": 640.0,
    "aisle_y": 130.0,
    "floor_spacing": 250.0,
    "slot_center_x": 80.0,
    "column_spacing": 100.0,
    "bay_approach_offset": 40.0,
}


def get_facility_layout(facility_id: str) -> dict | None:
    facility = db.reference(f"facilities/{facility_id}").get()
    if not isinstance(facility, dict):
        return None
    return facility.get("navigation_layout")


def _coordinates(slot: dict, layout: dict) -> tuple[int, int, int] | None:
    zone_order = layout.get("zone_order")
    if not isinstance(zone_order, list) or not zone_order or layout.get("entrance_zone") not in zone_order:
        return None
    zone = str(slot.get("zone", ""))
    if zone not in zone_order:
        return None
    match = re.search(r"(\d+)$", str(slot.get("slot_id", "")))
    if not match:
        return None
    number = int(match.group(1))
    row = slot.get("row")
    column = slot.get("column")
    if row is None:
        row = (number - 1) // 6
    if column is None:
        column = (number - 1) % 6
    if not isinstance(row, int) or not isinstance(column, int) or row not in (0, 1) or not 0 <= column < 6:
        return None
    return zone_order.index(zone), row, column


def route_to_slot(slot: dict, layout: dict | None) -> dict | None:
    """Return the connected aisle/ramp path and its layout distance."""
    if not isinstance(layout, dict):
        return None
    coordinates = _coordinates(slot, layout)
    if coordinates is None:
        return None
    zone_order = layout["zone_order"]
    entrance_zone = layout["entrance_zone"]
    floor_index, row, column = coordinates
    entrance_index = zone_order.index(entrance_zone)
    try:
        lane_start_x = float(layout["aisle_start_x"])
        ramp_x = float(layout["ramp_x"])
        aisle_y = float(layout["aisle_y"])
        floor_spacing = float(layout["floor_spacing"])
        slot_center_x = float(layout["slot_center_x"])
        column_spacing = float(layout["column_spacing"])
        approach_offset = float(layout["bay_approach_offset"])
    except (KeyError, TypeError, ValueError):
        return None
    lane_y = aisle_y + (floor_index - entrance_index) * floor_spacing
    entrance_y = aisle_y
    target_x = slot_center_x + column * column_spacing
    target_y = lane_y + (-approach_offset if row == 0 else approach_offset)

    points = [{"x": lane_start_x, "y": entrance_y, "kind": "entrance", "zone": entrance_zone}]
    steps = [f"Start at the main entrance in Zone {entrance_zone}."]
    if floor_index == entrance_index:
        points.append({"x": target_x, "y": entrance_y, "kind": "aisle", "zone": entrance_zone})
        steps.append(f"Follow the Zone {entrance_zone} driving aisle to the assigned bay.")
    else:
        points.append({"x": ramp_x, "y": entrance_y, "kind": "aisle", "zone": entrance_zone})
        step = 1 if floor_index > entrance_index else -1
        for next_floor in range(entrance_index + step, floor_index + step, step):
            zone = zone_order[next_floor]
            next_lane_y = aisle_y + (next_floor - entrance_index) * floor_spacing
            points.append({"x": ramp_x, "y": next_lane_y, "kind": "ramp", "zone": zone})
            steps.append(f"Take the connected ramp to Zone {zone}.")
        target_zone = zone_order[floor_index]
        points.append({"x": target_x, "y": lane_y, "kind": "aisle", "zone": target_zone})
        steps.append(f"Follow the Zone {target_zone} driving aisle to the assigned bay.")
    target_zone = zone_order[floor_index]
    points.append({"x": target_x, "y": target_y, "kind": "bay_entry", "zone": target_zone})
    steps.append(f"Turn into Slot {slot['slot_id']}.")
    distance = sum(hypot(b["x"] - a["x"], b["y"] - a["y"])
                   for a, b in zip(points, points[1:]))
    return {
        "entrance": f"Main entrance, Zone {entrance_zone}",
        "distance_units": round(distance, 2),
        "points": points,
        "steps": steps,
    }
