"""Process-local smart-parking workflow used only by the labeled demo mode.

This service deliberately does not call Firebase or claim that cameras/sensors
are attached. Its lock and event ledger let the API exercise the same workflow
rules safely across concurrent demo requests in one backend process.
"""
from collections import OrderedDict
from copy import deepcopy
import hashlib
import hmac
import secrets
from threading import RLock
import uuid

from ..config import get_settings
from ..errors import Conflict, NotFound
from ..models import DemoAllocate, DemoEntryConfirm, DemoEntryCreate, DemoExitCameraEvent, DemoQRConsume, DemoSensorEvent
from .common import now_ms


class DemoWorkflow:
    def __init__(self):
        self._lock = RLock()
        self.reset()

    def reset(self):
        with getattr(self, "_lock", RLock()):
            self.entries = {}
            self.token_index = {}
            self.entry_event_index = {}
            self.active_by_plate = {}
            self.reserved_slots = {}
            self.allocation_requests = {}
            self.sensor_events = OrderedDict()
            self.exit_events = OrderedDict()
            self.sensor_readings = {}
            self.activity = []

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("ascii")).hexdigest()

    def _issue_token(self, entry: dict, now: int) -> str:
        old_digest = entry.get("qr_token_hash")
        if old_digest:
            self.token_index.pop(old_digest, None)
        token = secrets.token_urlsafe(32)
        digest = self._token_hash(token)
        entry["qr_token_status"] = "issued"
        entry["qr_token_hash"] = digest
        entry["qr_expires_at"] = now + get_settings().demo_entry_qr_ttl_seconds * 1000
        self.token_index[digest] = entry["session_id"]
        return token

    def _log(self, kind: str, entry: dict, text: str, timestamp: int) -> None:
        self.activity.insert(0, {
            "event_id": uuid.uuid4().hex,
            "kind": kind,
            "session_id": entry.get("session_id"),
            "registration_number": entry.get("registration_number"),
            "slot_id": entry.get("slot_id"),
            "timestamp": timestamp,
            "text": text,
        })
        del self.activity[100:]

    def _expire_locked(self, now: int) -> int:
        expired = 0
        for entry in self.entries.values():
            if entry.get("qr_token_status") == "issued" and entry.get("qr_expires_at", 0) <= now:
                self.token_index.pop(entry.get("qr_token_hash"), None)
                entry["qr_token_status"] = "expired"
            if entry.get("status") == "awaiting_scan" and entry.get("entry_expires_at", 0) <= now:
                entry["status"] = "expired"
                entry["ended_at"] = now
                self.active_by_plate.pop(entry["registration_number"], None)
                expired += 1
            elif entry.get("status") == "reserved" and entry.get("reserved_until", 0) <= now:
                self.reserved_slots.pop(entry.get("slot_id"), None)
                self.sensor_readings.pop(entry.get("slot_id"), None)
                entry["status"] = "expired"
                entry["ended_at"] = now
                entry["qr_token_status"] = "expired" if entry.get("qr_token_status") == "issued" else entry.get("qr_token_status")
                self.active_by_plate.pop(entry["registration_number"], None)
                self._log("reservation_expired", entry, f"Reservation for {entry['slot_id']} expired", now)
                expired += 1
        return expired

    def _entry_out(self, entry: dict, token: str | None = None) -> dict:
        safe = {key: value for key, value in entry.items() if key not in {"qr_token_hash"}}
        safe["requires_manual_confirmation"] = entry.get("status") == "awaiting_manual_confirmation"
        safe.update({"mode": "demo", "camera_status": "simulated", "sensor_status": "simulated"})
        if token:
            safe["qr_token"] = token
        return deepcopy(safe)

    def create_entry(self, request: DemoEntryCreate) -> dict:
        with self._lock:
            now = now_ms()
            self._expire_locked(now)
            existing_event = self.entry_event_index.get(request.camera_event_id)
            if existing_event:
                entry = self.entries[existing_event]
                if entry["status"] in {"awaiting_scan", "awaiting_manual_confirmation"}:
                    token = self._issue_token(entry, now) if entry["status"] == "awaiting_scan" else None
                    return self._entry_out(entry, token)
                return self._entry_out(entry)

            existing_id = self.active_by_plate.get(request.registration_number)
            existing = self.entries.get(existing_id) if existing_id else None
            if existing and existing["status"] in {"awaiting_scan", "awaiting_manual_confirmation"}:
                self.entry_event_index[request.camera_event_id] = existing["session_id"]
                token = self._issue_token(existing, now) if existing["status"] == "awaiting_scan" else None
                return self._entry_out(existing, token)
            if existing and existing["status"] in {"reserved", "in_use"}:
                raise Conflict("This vehicle already has an active demo parking session", code="active_demo_session")

            session_id = f"DSE-{uuid.uuid4().hex.upper()}"
            needs_confirmation = (request.confidence < get_settings().plate_recognition_min_confidence
                                  and not request.manual_confirmation)
            entry = {
                "session_id": session_id,
                "registration_number": request.registration_number,
                "vehicle_type": request.vehicle_type.value,
                "entry_timestamp": now,
                "anpr_confidence": request.confidence,
                "anpr_status": "manual_confirmation_required" if needs_confirmation else "confirmed",
                "manual_confirmation": bool(request.manual_confirmation),
                "status": "awaiting_manual_confirmation" if needs_confirmation else "awaiting_scan",
                "qr_token_status": "not_issued",
                "created_at": now,
                "entry_expires_at": now + max(600_000, get_settings().demo_entry_qr_ttl_seconds * 4_000),
                "exit_camera_verification": "pending",
                "slot_empty_verification": "pending",
            }
            self.entries[session_id] = entry
            self.active_by_plate[request.registration_number] = session_id
            self.entry_event_index[request.camera_event_id] = session_id
            token = self._issue_token(entry, now) if not needs_confirmation else None
            self._log("entry_detected", entry, f"Demo ANPR detected {request.registration_number}", now)
            return self._entry_out(entry, token)

    def confirm_entry(self, session_id: str, request: DemoEntryConfirm) -> dict:
        with self._lock:
            now = now_ms()
            self._expire_locked(now)
            entry = self.entries.get(session_id)
            if not entry:
                raise NotFound("Demo entry session not found")
            if entry["status"] != "awaiting_manual_confirmation":
                raise Conflict("This entry does not need manual confirmation", code="confirmation_not_required")
            other_id = self.active_by_plate.get(request.registration_number)
            other = self.entries.get(other_id) if other_id else None
            if other and other_id != session_id and other["status"] in {"awaiting_scan", "reserved", "in_use"}:
                raise Conflict("This vehicle already has an active demo parking session", code="active_demo_session")
            old_plate = entry["registration_number"]
            if self.active_by_plate.get(old_plate) == session_id:
                self.active_by_plate.pop(old_plate, None)
            entry["registration_number"] = request.registration_number
            entry["vehicle_type"] = request.vehicle_type.value
            entry["manual_confirmation"] = True
            entry["anpr_status"] = "manually_confirmed"
            entry["status"] = "awaiting_scan"
            self.active_by_plate[request.registration_number] = session_id
            token = self._issue_token(entry, now)
            self._log("entry_confirmed", entry, f"Demo entry confirmed for {request.registration_number}", now)
            return self._entry_out(entry, token)

    def _allocate_locked(self, entry: dict, request: DemoAllocate, now: int, *, consume_token=False) -> dict:
        previous = self.allocation_requests.get(request.request_id)
        if previous:
            if previous["session_id"] != entry["session_id"]:
                raise Conflict("Request id already used for another demo session", code="request_id_reused")
            return self._entry_out(self.entries[entry["session_id"]])
        if entry["status"] != "awaiting_scan":
            if entry["status"] == "reserved":
                return self._entry_out(entry)
            raise Conflict("Demo entry is not ready for slot assignment", code="entry_not_ready")

        candidates = sorted(request.candidates, key=lambda candidate: (candidate.distance_units, candidate.slot_id))
        selected = next((candidate for candidate in candidates if candidate.slot_id not in self.reserved_slots), None)
        if not selected:
            raise Conflict("No demo slots are currently available. Refresh and try again.", code="parking_full")

        entry["slot_id"] = selected.slot_id
        entry["route_distance_units"] = selected.distance_units
        entry["reservation_timestamp"] = now
        entry["reserved_until"] = now + get_settings().demo_reservation_ttl_seconds * 1000
        entry["status"] = "reserved"
        entry["sensor_status"] = "simulated"
        self.reserved_slots[selected.slot_id] = entry["session_id"]
        self.sensor_readings.pop(selected.slot_id, None)
        if consume_token:
            entry["qr_token_status"] = "used"
            entry["qr_consumed_at"] = now
            if entry.get("qr_token_hash"):
                self.token_index.pop(entry["qr_token_hash"], None)
        else:
            if entry.get("qr_token_hash"):
                self.token_index.pop(entry["qr_token_hash"], None)
            entry["qr_token_status"] = "bypassed_manual_flow"
        self.allocation_requests[request.request_id] = {
            "session_id": entry["session_id"], "slot_id": selected.slot_id,
            "token_hash": self._token_hash(request.token) if consume_token else None,
        }
        self._log("slot_reserved", entry, f"Demo slot {selected.slot_id} reserved", now)
        return self._entry_out(entry)

    def allocate_entry(self, session_id: str, request: DemoAllocate) -> dict:
        with self._lock:
            now = now_ms()
            self._expire_locked(now)
            entry = self.entries.get(session_id)
            if not entry:
                raise NotFound("Demo entry session not found")
            return self._allocate_locked(entry, request, now)

    def consume_qr(self, request: DemoQRConsume) -> dict:
        with self._lock:
            now = now_ms()
            self._expire_locked(now)
            token_digest = self._token_hash(request.token)
            session_id = self.token_index.get(token_digest)
            if session_id is None:
                # Idempotent retry by the same browser request is safe after the
                # token is consumed; another request id is a reuse attempt.
                previous = self.allocation_requests.get(request.request_id)
                if previous and hmac.compare_digest(previous.get("token_hash") or "", token_digest):
                    return self._entry_out(self.entries[previous["session_id"]])
                raise Conflict("This demo QR is expired, invalid, or already used", code="qr_unavailable")
            entry = self.entries.get(session_id)
            if not entry or entry.get("qr_token_status") != "issued" or entry.get("qr_expires_at", 0) <= now:
                raise Conflict("This demo QR is expired, invalid, or already used", code="qr_unavailable")
            if not request.candidates:
                raise Conflict("No demo slots are currently available. Refresh and try again.", code="parking_full")
            result = self._allocate_locked(entry, request, now, consume_token=True)
            entry["qr_token_status"] = "used"
            return result

    def sensor_event(self, request: DemoSensorEvent) -> dict:
        with self._lock:
            now = now_ms()
            self._expire_locked(now)
            if request.event_id in self.sensor_events:
                return deepcopy(self.sensor_events[request.event_id])
            entry = self.entries.get(request.session_id)
            if not entry:
                raise NotFound("Demo parking session not found")
            if entry.get("slot_id") != request.slot_id or self.reserved_slots.get(request.slot_id) != request.session_id:
                raise Conflict("Sensor event does not match the session's assigned slot", code="sensor_slot_mismatch")
            if entry["status"] not in {"reserved", "in_use"}:
                raise Conflict("Demo parking session is not active", code="session_not_active")

            reading = self.sensor_readings.get(request.slot_id)
            if not reading or reading["occupied"] != request.occupied:
                reading = {"occupied": request.occupied, "count": 1}
            else:
                reading["count"] += 1
            self.sensor_readings[request.slot_id] = reading
            stable_count = get_settings().sensor_stable_readings
            stable = reading["count"] >= stable_count
            if stable and request.occupied and entry["status"] == "reserved":
                entry["status"] = "in_use"
                entry["parking_started_at"] = now
                entry["sensor_arrival_verified_at"] = now
                entry["slot_empty_verification"] = "pending"
                self._log("parking_started", entry, f"Stable demo sensor readings confirmed occupancy at {request.slot_id}", now)
            elif stable and not request.occupied and entry["status"] == "in_use":
                entry["slot_empty_verification"] = "verified"
                entry["slot_empty_verified_at"] = now
                self._log("slot_empty_verified", entry, f"Stable demo sensor readings confirmed {request.slot_id} is empty", now)

            if stable and request.occupied and entry["status"] == "in_use":
                entry["slot_empty_verification"] = "pending"
                entry.pop("slot_empty_verified_at", None)
            completed = self._complete_if_verified(entry, now)
            result = {
                "mode": "demo", "event_id": request.event_id, "duplicate": False,
                "stable": stable, "stable_readings": min(reading["count"], stable_count),
                "required_readings": stable_count, "session": self._entry_out(entry),
                "completed": completed,
            }
            self._remember_event(self.sensor_events, request.event_id, result)
            return deepcopy(result)

    def exit_camera_event(self, request: DemoExitCameraEvent) -> dict:
        with self._lock:
            now = now_ms()
            self._expire_locked(now)
            if request.event_id in self.exit_events:
                return deepcopy(self.exit_events[request.event_id])
            session_id = self.active_by_plate.get(request.registration_number)
            entry = self.entries.get(session_id) if session_id else None
            if not entry or entry.get("status") != "in_use":
                result = {"mode": "demo", "event_id": request.event_id, "verified": False,
                          "manual_review": True, "reason": "No active occupied demo session matched this plate."}
                self._remember_event(self.exit_events, request.event_id, result)
                return deepcopy(result)
            if request.confidence < get_settings().plate_recognition_min_confidence:
                entry["exit_camera_verification"] = "manual_review"
                entry["exit_camera_confidence"] = request.confidence
                result = {"mode": "demo", "event_id": request.event_id, "verified": False,
                          "manual_review": True, "reason": "Exit plate confidence is below the confirmation threshold.",
                          "session": self._entry_out(entry)}
                self._remember_event(self.exit_events, request.event_id, result)
                return deepcopy(result)

            entry["exit_camera_verification"] = "verified"
            entry["exit_camera_verified_at"] = now
            entry["exit_camera_confidence"] = request.confidence
            completed = self._complete_if_verified(entry, now)
            self._log("exit_camera_verified", entry, f"Demo exit camera verified {request.registration_number}", now)
            result = {"mode": "demo", "event_id": request.event_id, "verified": True,
                      "manual_review": False, "completed": completed,
                      "session": self._entry_out(entry)}
            self._remember_event(self.exit_events, request.event_id, result)
            return deepcopy(result)

    @staticmethod
    def _remember_event(store: OrderedDict, event_id: str, result: dict) -> None:
        store[event_id] = deepcopy(result)
        store.move_to_end(event_id)
        while len(store) > 5000:
            store.popitem(last=False)

    def _complete_if_verified(self, entry: dict, now: int) -> bool:
        if (entry.get("status") != "in_use"
                or entry.get("exit_camera_verification") != "verified"
                or entry.get("slot_empty_verification") != "verified"):
            return False
        entry["status"] = "completed"
        entry["exit_timestamp"] = now
        entry["total_duration_ms"] = max(0, now - entry["parking_started_at"])
        entry["ended_at"] = now
        self.reserved_slots.pop(entry.get("slot_id"), None)
        self.active_by_plate.pop(entry["registration_number"], None)
        self._log("parking_completed", entry, f"Demo parking completed for {entry['registration_number']}", now)
        return True

    def sweep_expired(self) -> int:
        with self._lock:
            return self._expire_locked(now_ms())

    def state(self) -> dict:
        with self._lock:
            self._expire_locked(now_ms())
            entries = sorted(self.entries.values(), key=lambda entry: entry["created_at"], reverse=True)
            active = [entry for entry in entries if entry["status"] in {"awaiting_scan", "awaiting_manual_confirmation", "reserved", "in_use"}]
            occupied = [entry for entry in entries if entry["status"] == "in_use"]
            completed = [entry for entry in entries if entry["status"] == "completed"]
            return {
                "mode": "demo",
                "hardware": {"entry_camera": "simulated", "exit_camera": "simulated", "sensors": "simulated"},
                "thresholds": {"sensor_stable_readings": get_settings().sensor_stable_readings,
                               "plate_confidence": get_settings().plate_recognition_min_confidence},
                "vehicles_detected": len(self.entry_event_index),
                "active_sessions": len(active),
                "occupied_sessions": len(occupied),
                "completed_sessions": len(completed),
                "reserved_slots": sorted(self.reserved_slots),
                "sessions": [self._entry_out(entry) for entry in entries[:100]],
                "activity": deepcopy(self.activity[:50]),
            }


workflow = DemoWorkflow()
