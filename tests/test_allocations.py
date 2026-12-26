import copy
import time
import unittest
from unittest.mock import Mock, patch

from app.errors import Conflict, Forbidden, Unauthorized
from app.models import AllocationCreate, PhysicalStatus
from app.security import CurrentUser, get_customer, require_admin
from app.services import allocations, navigation, slots
from app.services import guest_sessions
from app.services import common
from firebase_admin.exceptions import InvalidArgumentError


class AllocationWorkflowTests(unittest.TestCase):
    user = CurrentUser(uid="driver-1")
    vehicle = {"vehicle_id": "VH-1234", "owner_uid": "driver-1", "registration_number": "TN58AB1234"}

    def setUp(self):
        self.lock = object()
        self.lock_patch = patch.object(allocations, "_allocation_lock", return_value=(self.lock, False))
        self.release_patch = patch.object(allocations, "_release_lock")
        self.vehicle_patch = patch.object(allocations, "_vehicle_for_user", return_value=self.vehicle)
        self.active_patch = patch.object(allocations, "_active_allocation", return_value=None)
        self.shape_patch = patch.object(allocations, "_shape", side_effect=lambda value: value)
        self.layout_patch = patch.object(allocations.navigation, "get_facility_layout",
                                         return_value=navigation.DEMO_NAVIGATION_LAYOUT)
        for item in (self.lock_patch, self.release_patch, self.vehicle_patch,
                     self.active_patch, self.shape_patch, self.layout_patch):
            item.start()
            self.addCleanup(item.stop)

    @staticmethod
    def available(slot_id, zone="A"):
        return {"slot_id": slot_id, "facility_id": "MALL-01", "zone": zone,
                "status": "Available", "floor": "Ground Floor"}

    def test_auto_park_uses_nearest_available_bay(self):
        candidates = [self.available("A-07"), self.available("B-01", "B"),
                      self.available("A-02"), self.available("A-01")]
        with patch.object(allocations.slots, "list_slots", return_value=candidates), \
                patch.object(allocations.bookings, "create_booking", side_effect=lambda _u, req, *, allocation: {
                    "booking_id": "BK-1", "slot_id": req.slot_id, **allocation}) as create:
            result = allocations.allocate(self.user, AllocationCreate(
                facility_id="MALL-01", registration_number="TN58AB1234"))

        self.assertEqual(result["slot_id"], "A-01")
        self.assertEqual(create.call_args.kwargs["allocation"]["allocation_method"], "auto")
        self.assertEqual(create.call_args.kwargs["allocation"]["navigation_route"]["points"][-1]["kind"], "bay_entry")

    def test_auto_park_uses_connected_ramp_distance_and_skips_unavailable_slots(self):
        candidates = [
            {**self.available("A-01"), "status": "Occupied"},
            {**self.available("A-02"), "status": "Unknown"},
            {**self.available("A-03"), "status": "Reserved"},
            self.available("C-01", "C"),
            self.available("B-01", "B"),
        ]
        with patch.object(allocations.slots, "list_slots", return_value=candidates), \
                patch.object(allocations.bookings, "create_booking", side_effect=lambda _u, req, *, allocation: {
                    "booking_id": "BK-RAMP", "slot_id": req.slot_id, **allocation}):
            result = allocations.allocate(self.user, AllocationCreate(
                facility_id="MALL-01", registration_number="TN58AB1234"))

        self.assertEqual(result["slot_id"], "B-01")
        route = result["navigation_route"]
        self.assertEqual(route["entrance"], "Main entrance, Zone A")
        self.assertIn({"x": 640.0, "y": 380.0, "kind": "ramp", "zone": "B"}, route["points"])

    def test_auto_park_tries_next_route_candidate_after_atomic_conflict(self):
        candidates = [self.available("A-01"), self.available("A-02")]
        conflict = Conflict("Slot is not available", code="slot_unavailable")
        with patch.object(allocations.slots, "list_slots", return_value=candidates), \
                patch.object(allocations.bookings, "create_booking", side_effect=[conflict, {
                    "booking_id": "BK-NEXT", "slot_id": "A-02", "allocation_method": "auto"
                }]) as create:
            result = allocations.allocate(self.user, AllocationCreate(
                facility_id="MALL-01", registration_number="TN58AB1234"))
        self.assertEqual(result["slot_id"], "A-02")
        self.assertEqual(create.call_count, 2)

    def test_manual_park_reserves_the_requested_bay(self):
        candidates = [self.available("A-01"), self.available("B-02", "B")]
        with patch.object(allocations.slots, "list_slots", return_value=candidates), \
                patch.object(allocations.bookings, "create_booking", side_effect=lambda _u, req, *, allocation: {
                    "booking_id": "BK-2", "slot_id": req.slot_id, **allocation}) as create:
            result = allocations.allocate(self.user, AllocationCreate(
                facility_id="MALL-01", registration_number="TN58AB1234", slot_id="B-02"))

        self.assertEqual(result["slot_id"], "B-02")
        self.assertEqual(create.call_args.kwargs["allocation"]["allocation_method"], "manual")

    def test_manual_park_rejects_occupied_or_reserved_slot(self):
        slots_in_facility = [self.available("A-01"), {**self.available("A-02"), "status": "Reserved"}]
        with patch.object(allocations.slots, "list_slots", return_value=slots_in_facility), \
                patch.object(allocations.bookings, "create_booking") as create:
            with self.assertRaises(Conflict) as caught:
                allocations.allocate(self.user, AllocationCreate(
                    facility_id="MALL-01", registration_number="TN58AB1234", slot_id="A-02"))
        self.assertEqual(caught.exception.code, "slot_unavailable")
        create.assert_not_called()

    def test_auto_park_reports_full_when_no_available_bays(self):
        occupied = [{**self.available("A-01"), "status": "Occupied"}]
        with patch.object(allocations.slots, "list_slots", return_value=occupied):
            with self.assertRaises(Conflict) as caught:
                allocations.allocate(self.user, AllocationCreate(
                    facility_id="MALL-01", registration_number="TN58AB1234"))
        self.assertEqual(caught.exception.code, "parking_full")
        self.assertEqual(caught.exception.message, "Sorry, no parking slots are currently available.")


class IndoorRouteTests(unittest.TestCase):
    def test_route_enters_the_exact_row_and_column_of_assigned_slot(self):
        route = navigation.route_to_slot({"slot_id": "B-08", "zone": "B", "row": 1, "column": 1},
                                          navigation.DEMO_NAVIGATION_LAYOUT)
        self.assertEqual(route["points"][0]["kind"], "entrance")
        self.assertEqual(route["points"][-1], {"x": 180.0, "y": 420.0, "kind": "bay_entry", "zone": "B"})
        self.assertGreater(route["distance_units"], 0)

    def test_unknown_zone_or_out_of_layout_slot_is_unreachable(self):
        self.assertIsNone(navigation.route_to_slot({"slot_id": "D-01", "zone": "D"},
                                                   navigation.DEMO_NAVIGATION_LAYOUT))
        self.assertIsNone(navigation.route_to_slot({"slot_id": "A-13", "zone": "A"},
                                                   navigation.DEMO_NAVIGATION_LAYOUT))

    def test_zone_c_route_uses_its_ramp_and_exact_slot_coordinates(self):
        route = navigation.route_to_slot({"slot_id": "C-12", "zone": "C", "row": 1, "column": 5},
                                          navigation.DEMO_NAVIGATION_LAYOUT)
        self.assertIn({"x": 640.0, "y": 630.0, "kind": "ramp", "zone": "C"}, route["points"])
        self.assertEqual(route["points"][-1], {"x": 580.0, "y": 670.0, "kind": "bay_entry", "zone": "C"})


class AtomicSlotReservationTests(unittest.TestCase):
    def test_second_atomic_claim_cannot_reserve_an_already_reserved_slot(self):
        state = {"slot_id": "A-01", "facility_id": "MALL-01", "zone": "A",
                 "physical_status": "available", "status": "Available"}

        class FakeReference:
            def transaction(self, callback):
                updated = callback(copy.deepcopy(state))
                state.clear()
                state.update(copy.deepcopy(updated))
                return copy.deepcopy(state)

        with patch.object(slots.db, "reference", return_value=FakeReference()), \
                patch.object(slots, "after_change"):
            slots.reserve_slot("A-01", "BK-1", 9_999_999_999_999)
            with self.assertRaises(Conflict) as caught:
                slots.reserve_slot("A-01", "BK-2", 9_999_999_999_999)

        self.assertEqual(caught.exception.code, "slot_unavailable")
        self.assertEqual(state["booking_id"], "BK-1")


class SlotLifecycleTests(unittest.TestCase):
    def test_sensor_arrival_and_departure_drive_reserved_occupied_available(self):
        state = {"slot_id": "A-01", "facility_id": "MALL-01", "zone": "A",
                 "physical_status": "available", "status": "Reserved",
                 "booking_id": "BK-1", "reserved_until": 9_999_999_999_999,
                 "booking_in_use": None}
        events = []

        class FakeReference:
            def transaction(self, callback):
                updated = callback(copy.deepcopy(state))
                state.clear()
                state.update(copy.deepcopy(updated))
                return copy.deepcopy(state)

        with patch.object(slots.db, "reference", return_value=FakeReference()), \
                patch.object(slots, "after_change"), \
                patch.object(slots, "run_side_effects", side_effect=events.append):
            arrived = slots.apply_physical_status("A-01", PhysicalStatus.OCCUPIED, source="sensor")
            self.assertEqual(arrived["status"], "Occupied")
            self.assertTrue(arrived["booking_in_use"])
            self.assertEqual(events[0]["booking_in_use"], "BK-1")

            departed = slots.apply_physical_status("A-01", PhysicalStatus.AVAILABLE, source="sensor")

        self.assertEqual(departed["status"], "Available")
        self.assertIsNone(departed["booking_id"])
        self.assertEqual(events[1]["booking_complete"], "BK-1")


class AllocationLockTests(unittest.TestCase):
    def test_release_uses_an_expired_value_instead_of_null_transaction(self):
        state = {"token": "current-token", "expires_at": 123}

        class FakeReference:
            def transaction(self, callback):
                state.update(callback(dict(state)))

        allocations._release_lock(FakeReference(), "current-token")
        self.assertEqual(state, {"token": "", "expires_at": 0})

    def test_stale_release_cannot_clear_a_new_lock(self):
        state = {"token": "new-token", "expires_at": 456}

        class FakeReference:
            def transaction(self, callback):
                result = callback(dict(state))
                if result is not None:
                    state.clear()
                    state.update(result)

        allocations._release_lock(FakeReference(), "old-token")
        self.assertEqual(state, {"token": "new-token", "expires_at": 456})


class FirebaseIndexFallbackTests(unittest.TestCase):
    def test_query_scans_small_collection_when_firebase_index_is_missing(self):
        class IndexedReference:
            def order_by_child(self, _child): return self
            def equal_to(self, _value): return self
            def get(self): raise InvalidArgumentError('Index not defined')

        class RootReference:
            def get(self):
                return {"A-01": {"facility_id": "MALL-01"},
                        "B-01": {"facility_id": "OTHER"}}

        with patch.object(common.db, "reference", side_effect=[IndexedReference(), RootReference()]):
            found = common.query_child("slots", "facility_id", "MALL-01")
        self.assertEqual(list(found), ["A-01"])


class GuestAccessTests(unittest.TestCase):
    def test_guest_capability_is_hashed_and_cannot_access_admin_routes(self):
        token = "A" * 43
        session_ref = Mock()
        session_ref.get.return_value = {"expires_at": int(time.time() * 1000) + 60_000}
        with patch("app.security.db.reference", return_value=session_ref):
            guest = get_customer(None, token)
        self.assertEqual(guest.role, "guest")
        self.assertTrue(guest.uid.startswith("guest_"))
        self.assertNotIn(token, guest.uid)
        with self.assertRaises(Forbidden):
            require_admin(guest)

    def test_guest_capability_must_have_expected_random_token_shape(self):
        with self.assertRaises(Unauthorized):
            get_customer(None, "not-a-random-guest-token")

    def test_issued_guest_token_is_not_stored_in_realtime_database(self):
        token = "B" * 43
        ref = Mock()
        db_ref = Mock(return_value=ref)
        with patch.object(guest_sessions.secrets, "token_urlsafe", return_value=token), \
                patch.object(guest_sessions.db, "reference", db_ref), \
                patch.object(guest_sessions, "now_ms", return_value=1_000):
            result = guest_sessions.create_guest_session()

        key = guest_sessions.hashlib.sha256(token.encode("ascii")).hexdigest()
        db_ref.assert_called_once_with(f"guest_sessions/{key}")
        stored = ref.set.call_args.args[0]
        self.assertNotIn("guest_token", stored)
        self.assertEqual(result["guest_token"], token)


if __name__ == "__main__":
    unittest.main()
