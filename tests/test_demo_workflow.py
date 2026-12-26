import unittest
import uuid
from unittest.mock import patch

from app.errors import Conflict
from app.models import (
    DemoAllocate, DemoEntryConfirm, DemoEntryCreate, DemoExitCameraEvent,
    DemoQRConsume, DemoSensorEvent, DemoSlotCandidate, VehicleType,
)
from app.services import demo_workflow


def event_id():
    return str(uuid.uuid4())


def candidate(slot_id="A-01", distance=10):
    return DemoSlotCandidate(slot_id=slot_id, distance_units=distance)


class DemoWorkflowTests(unittest.TestCase):
    def setUp(self):
        demo_workflow.workflow.reset()

    def create_entry(self, plate="TN58AB1234", confidence=0.99, manual=False):
        return demo_workflow.workflow.create_entry(DemoEntryCreate(
            registration_number=plate, confidence=confidence,
            camera_event_id=event_id(), vehicle_type=VehicleType.CAR,
            manual_confirmation=manual,
        ))

    def allocate(self, entry, *candidates):
        return demo_workflow.workflow.allocate_entry(entry["session_id"], DemoAllocate(
            request_id=event_id(), candidates=list(candidates or (candidate(),)),
        ))

    def sensor(self, entry, occupied, prefix):
        result = None
        for index in range(3):
            result = demo_workflow.workflow.sensor_event(DemoSensorEvent(
                event_id=f"{prefix}-{index}-" + event_id(),
                session_id=entry["session_id"], slot_id=entry["slot_id"],
                occupied=occupied,
            ))
        return result

    def test_low_confidence_anpr_requires_manual_confirmation_before_qr(self):
        entry = self.create_entry(confidence=0.4)
        self.assertTrue(entry["requires_manual_confirmation"])
        self.assertNotIn("qr_token", entry)

        confirmed = demo_workflow.workflow.confirm_entry(entry["session_id"], DemoEntryConfirm(
            registration_number="TN58AB1234", vehicle_type=VehicleType.CAR,
        ))
        self.assertFalse(confirmed["requires_manual_confirmation"])
        self.assertTrue(confirmed["qr_token"])
        self.assertEqual(confirmed["anpr_status"], "manually_confirmed")

    def test_duplicate_entry_events_do_not_create_duplicate_sessions(self):
        request = DemoEntryCreate(registration_number="TN58AB1234", confidence=0.99,
                                  camera_event_id="camera-event-123", vehicle_type=VehicleType.CAR)
        first = demo_workflow.workflow.create_entry(request)
        second = demo_workflow.workflow.create_entry(request)
        self.assertEqual(first["session_id"], second["session_id"])
        self.assertEqual(len(demo_workflow.workflow.entries), 1)

    def test_qr_is_single_use_and_allocation_is_nearest_available_candidate(self):
        entry = self.create_entry()
        request = DemoQRConsume(
            token=entry["qr_token"], request_id=event_id(),
            candidates=[candidate("C-01", 50), candidate("B-01", 25), candidate("A-02", 11)],
        )
        assigned = demo_workflow.workflow.consume_qr(request)
        self.assertEqual(assigned["slot_id"], "A-02")
        self.assertEqual(assigned["qr_token_status"], "used")

        retry = demo_workflow.workflow.consume_qr(request)
        self.assertEqual(retry["slot_id"], "A-02")
        with self.assertRaises(Conflict) as caught:
            demo_workflow.workflow.consume_qr(request.model_copy(update={"request_id": event_id()}))
        self.assertEqual(caught.exception.code, "qr_unavailable")

    def test_two_sessions_cannot_reserve_the_same_demo_slot(self):
        first = self.create_entry("TN58AB1001")
        second = self.create_entry("TN58AB1002")
        self.allocate(first, candidate("A-01", 1))
        with self.assertRaises(Conflict) as caught:
            self.allocate(second, candidate("A-01", 1))
        self.assertEqual(caught.exception.code, "parking_full")
        self.assertEqual(demo_workflow.workflow.reserved_slots["A-01"], first["session_id"])

    def test_timer_starts_only_after_required_stable_occupancy_readings(self):
        entry = self.create_entry()
        reserved = self.allocate(entry)
        for index in range(2):
            result = demo_workflow.workflow.sensor_event(DemoSensorEvent(
                event_id=f"arrive-{index}-" + event_id(), session_id=entry["session_id"],
                slot_id=reserved["slot_id"], occupied=True,
            ))
            self.assertFalse(result["stable"])
            self.assertNotIn("parking_started_at", result["session"])
        confirmed = demo_workflow.workflow.sensor_event(DemoSensorEvent(
            event_id="arrive-3-" + event_id(), session_id=entry["session_id"],
            slot_id=reserved["slot_id"], occupied=True,
        ))
        self.assertTrue(confirmed["stable"])
        self.assertEqual(confirmed["session"]["status"], "in_use")
        self.assertIsNotNone(confirmed["session"]["parking_started_at"])

    def test_duplicate_sensor_event_does_not_count_twice(self):
        entry = self.create_entry()
        reserved = self.allocate(entry)
        event = DemoSensorEvent(event_id="stable-reading-duplicate", session_id=entry["session_id"],
                                slot_id=reserved["slot_id"], occupied=True)
        first = demo_workflow.workflow.sensor_event(event)
        second = demo_workflow.workflow.sensor_event(event)
        self.assertEqual(first, second)
        self.assertEqual(second["stable_readings"], 1)

    def test_exit_camera_first_completes_only_after_stable_empty_sensor_readings(self):
        entry = self.create_entry()
        reserved = self.allocate(entry)
        self.sensor(reserved, True, "arrival")
        camera = demo_workflow.workflow.exit_camera_event(DemoExitCameraEvent(
            event_id=event_id(), registration_number=entry["registration_number"], confidence=0.99,
        ))
        self.assertFalse(camera["completed"])
        self.assertEqual(camera["session"]["status"], "in_use")
        departed = self.sensor(reserved, False, "departure")
        self.assertTrue(departed["completed"])
        self.assertEqual(departed["session"]["status"], "completed")
        self.assertGreaterEqual(departed["session"]["total_duration_ms"], 0)

    def test_empty_sensor_first_waits_for_exit_camera_verification(self):
        entry = self.create_entry()
        reserved = self.allocate(entry)
        self.sensor(reserved, True, "arrival")
        empty = self.sensor(reserved, False, "departure")
        self.assertFalse(empty["completed"])
        self.assertEqual(empty["session"]["slot_empty_verification"], "verified")
        camera = demo_workflow.workflow.exit_camera_event(DemoExitCameraEvent(
            event_id=event_id(), registration_number=entry["registration_number"], confidence=0.99,
        ))
        self.assertTrue(camera["completed"])
        self.assertEqual(camera["session"]["status"], "completed")

    def test_low_confidence_or_wrong_exit_plate_needs_manual_review(self):
        entry = self.create_entry()
        reserved = self.allocate(entry)
        self.sensor(reserved, True, "arrival")
        low = demo_workflow.workflow.exit_camera_event(DemoExitCameraEvent(
            event_id=event_id(), registration_number=entry["registration_number"], confidence=0.2,
        ))
        self.assertTrue(low["manual_review"])
        self.assertFalse(low["verified"])
        self.assertEqual(low["session"]["status"], "in_use")
        wrong = demo_workflow.workflow.exit_camera_event(DemoExitCameraEvent(
            event_id=event_id(), registration_number="TN58ZZ9999", confidence=0.99,
        ))
        self.assertTrue(wrong["manual_review"])
        self.assertEqual(demo_workflow.workflow.entries[entry["session_id"]]["status"], "in_use")

    def test_reservation_timeout_releases_slot(self):
        entry = self.create_entry()
        reserved = self.allocate(entry)
        with demo_workflow.workflow._lock:
            demo_workflow.workflow.entries[entry["session_id"]]["reserved_until"] = 1
        expired = demo_workflow.workflow.sweep_expired()
        self.assertGreaterEqual(expired, 1)
        self.assertNotIn(reserved["slot_id"], demo_workflow.workflow.reserved_slots)
        self.assertEqual(demo_workflow.workflow.entries[entry["session_id"]]["status"], "expired")


if __name__ == "__main__":
    unittest.main()
