import copy
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.errors import Conflict
from app.models import BookingCreate
from app.security import CurrentUser
from app.services import bookings, navigation


class BookingLimitTests(unittest.TestCase):
    user = CurrentUser(uid="booking-limit-user")

    def test_summary_counts_live_and_in_use_only_with_limit_ten(self):
        records = {
            "active": {"status": "active", "expires_at": 2_000},
            "in-use": {"status": "in_use", "expires_at": 1},
            "expired": {"status": "active", "expires_at": 999},
            "cancelled": {"status": "cancelled", "expires_at": 2_000},
            "completed": {"status": "completed", "expires_at": 2_000},
        }
        with patch.object(bookings, "_user_bookings", return_value=records), \
                patch.object(bookings, "now_ms", return_value=1_000), \
                patch.object(bookings, "get_settings", return_value=SimpleNamespace(max_active_bookings_per_user=10)):
            result = bookings.active_booking_summary(self.user)

        self.assertEqual(result, {"active_count": 2, "active_limit": 10})

    def test_eleventh_live_booking_is_rejected_before_slot_reservation(self):
        records = {str(i): {"status": "active", "expires_at": 2_000} for i in range(10)}
        with patch.object(bookings, "_active_booking_lock", return_value=(object(), False)), \
                patch.object(bookings, "_release_active_booking_lock"), \
                patch.object(bookings, "_user_bookings", return_value=records), \
                patch.object(bookings, "now_ms", return_value=1_000), \
                patch.object(bookings, "get_settings", return_value=SimpleNamespace(
                    max_active_bookings_per_user=10, booking_default_minutes=15, booking_max_minutes=120)), \
                patch.object(bookings.slot_svc, "reserve_slot") as reserve:
            with self.assertRaises(Conflict) as caught:
                bookings.create_booking(self.user, BookingCreate(slot_id="A-01"))

        self.assertEqual(caught.exception.code, "booking_limit")
        reserve.assert_not_called()

    def test_per_user_lock_prevents_concurrent_creates_from_exceeding_ten(self):
        now = 1_000
        active = {str(i): {"status": "active", "expires_at": 5_000} for i in range(9)}
        state = {"lock": None, "records": {}}
        mutex = threading.Lock()
        first_count_started = threading.Event()
        allow_first_count = threading.Event()
        results = []

        class Reference:
            def __init__(self, key):
                self.key = key

            def transaction(self, callback):
                with mutex:
                    current = copy.deepcopy(state[self.key])
                    updated = callback(current)
                    if updated is not None:
                        state[self.key] = copy.deepcopy(updated)
                    return copy.deepcopy(state[self.key])

        def user_bookings(_uid):
            if threading.current_thread().name == "first-booking":
                first_count_started.set()
                allow_first_count.wait(timeout=2)
            return {**active, **state["records"]}

        def ref_for(path):
            if path.startswith("booking_limit_locks/"):
                return Reference("lock")
            return Reference("records")

        def reserve_slot(slot_id, booking_id, expires_at):
            return {"slot_id": slot_id, "facility_id": "MALL-01", "zone": "A",
                    "status": "Reserved", "expires_at": expires_at, "booking_id": booking_id}

        def create_first():
            try:
                results.append(bookings.create_booking(self.user, BookingCreate(slot_id="A-01")))
            except Exception as exc:  # captured to assert on the test thread
                results.append(exc)

        with patch.object(bookings, "_user_bookings", side_effect=user_bookings), \
                patch.object(bookings, "now_ms", return_value=now), \
                patch.object(bookings, "get_settings", return_value=SimpleNamespace(
                    max_active_bookings_per_user=10, booking_default_minutes=15, booking_max_minutes=120)), \
                patch.object(bookings.db, "reference", side_effect=ref_for), \
                patch.object(bookings.slot_svc, "reserve_slot", side_effect=reserve_slot):
            first = threading.Thread(target=create_first, name="first-booking")
            first.start()
            self.assertTrue(first_count_started.wait(timeout=2))
            try:
                bookings.create_booking(self.user, BookingCreate(slot_id="A-02"))
            except Exception as exc:
                results.append(exc)
            allow_first_count.set()
            first.join(timeout=2)

        self.assertFalse(first.is_alive())
        self.assertEqual(sum(not isinstance(result, Exception) for result in results), 1)
        self.assertTrue(any(isinstance(result, Conflict) for result in results))


class BookingVehicleDetailsTests(unittest.TestCase):
    def test_booking_shape_uses_registered_vehicle_and_slot_specific_route(self):
        booking = {"booking_id": "BK-1", "vehicle_id": "VH-1", "slot_id": "A-12",
                   "facility_id": "MALL-01", "zone": "A", "row": 1, "column": 5}
        vehicle = {"registration_number": "TN58AB1234", "vehicle_type": "car"}
        with patch.object(bookings.vehicle_svc, "get_vehicle", return_value=vehicle), \
                patch.object(bookings.navigation, "get_facility_layout",
                             return_value=navigation.DEMO_NAVIGATION_LAYOUT):
            shaped = bookings._with_vehicle(booking)

        self.assertEqual(shaped["registration_number"], "TN58AB1234")
        self.assertEqual(shaped["vehicle_type"], "car")
        self.assertEqual(shaped["navigation_route"]["points"][-1],
                         {"x": 580.0, "y": 170.0, "kind": "bay_entry", "zone": "A"})


if __name__ == "__main__":
    unittest.main()
