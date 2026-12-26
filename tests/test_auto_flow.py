"""End-to-end automatic flow over HTTP against an in-memory database (no hardware, no Firebase)."""
import os
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from firebase_admin import db

from app.config import get_settings
from app.main import app
from scripts.seed_model_facility import seed
from tests.fake_db import FakeDB

KEY, OP = "d" * 40, "o" * 40


class AutoFlowTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"PARKING_MODE": "firebase", "DETECTOR_API_KEYS": KEY,
                                      "OPERATOR_API_KEYS": OP, "SENSOR_STABLE_READINGS": "3"})
        env.start()
        self.addCleanup(env.stop)
        get_settings.cache_clear()
        self.addCleanup(get_settings.cache_clear)
        self.store = FakeDB()
        p = patch.object(db, "reference", self.store.reference)
        p.start()
        self.addCleanup(p.stop)
        seed()
        self.api = TestClient(app)  # no lifespan: Firebase is never initialised
        for slot in ("A-01", "A-02", "A-03", "B-01", "B-02", "B-03", "C-01", "C-02"):
            self.sensor(slot, False)

    def device(self, path, body):
        r = self.api.post(f"/api/v1/detection/{path}", json=body, headers={"X-Detector-Key": KEY})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def enter(self, plate="TN38AB1234", confidence=0.95, event=None):
        return self.device("entry", {"event_id": event or uuid.uuid4().hex, "facility_id": "MODEL-01",
                                     "camera_id": "CAM-ENTRY", "registration_number": plate,
                                     "confidence": confidence})

    def sensor(self, slot, occupied, times=3):
        for _ in range(times):
            self.device("sensors", {"facility_id": "MODEL-01", "slot_id": slot, "occupied": occupied})

    def see(self, slot, plate, occupied=True, times=3, confidence=0.9):
        for _ in range(times):
            out = self.device("observations", {"facility_id": "MODEL-01", "slot_id": slot, "occupied": occupied,
                                               "registration_number": plate, "confidence": confidence})
        return out

    def leave(self, plate, confidence=0.95):
        return self.device("exit", {"event_id": uuid.uuid4().hex, "facility_id": "MODEL-01",
                                    "registration_number": plate, "confidence": confidence})

    def slot(self, slot_id):
        return self.api.get(f"/api/v1/slots/{slot_id}").json()

    def by_token(self, token):
        return self.api.get("/api/v1/visit", headers={"X-Visit-Token": token})

    def test_entry_allocates_nearest_and_issues_private_qr(self):
        r = self.enter()
        self.assertEqual(r["visit"]["assigned_slot_id"], "A-01")
        self.assertEqual(self.slot("A-01")["status"], "Reserved")
        self.assertEqual(self.by_token(r["qr_token"]).json()["registration_number"], "TN38AB1234")
        self.assertNotIn(r["qr_token"], str(self.store.data))
        self.assertEqual(self.by_token("x" * 43).status_code, 404)
        self.assertNotIn("TN38AB1234", self.api.get("/api/v1/facilities/MODEL-01/status").text)

    def test_duplicate_event_and_repeat_plate_make_one_session(self):
        a = self.enter(event="evt-1")
        self.assertTrue(self.enter(event="evt-1")["duplicate"])
        self.assertTrue(self.enter()["duplicate"])
        self.assertEqual(len(self.store.data["visits"]), 1)
        self.assertEqual(a["visit"]["visit_id"], next(iter(self.store.data["visits"])))

    def test_two_cars_never_share_a_slot(self):
        a, b = self.enter(), self.enter("TN38CD5678")
        self.assertNotEqual(a["visit"]["assigned_slot_id"], b["visit"]["assigned_slot_id"])

    def test_low_confidence_waits_for_operator(self):
        r = self.enter(confidence=0.4)
        self.assertEqual(r["visit"]["status"], "needs_review")
        self.assertNotIn("qr_token", r)
        url = f"/api/v1/operator/visits/{r['visit']['visit_id']}/confirm"
        body = {"registration_number": "TN38AB1234"}
        self.assertEqual(self.api.post(url, json=body).status_code, 401)
        ok = self.api.post(url, json=body, headers={"X-Operator-Key": OP})
        self.assertEqual(ok.json()["visit"]["assigned_slot_id"], "A-01")

    def test_wrong_slot_is_corrected_and_assigned_slot_freed(self):
        r = self.enter()
        self.sensor("B-02", True)  # one car is waiting, so it is matched provisionally
        self.see("B-02", "TN38AB1234")
        v = self.by_token(r["qr_token"]).json()
        self.assertEqual((v["assigned_slot_id"], v["actual_slot_id"], v["verified_occupied_slot_id"]),
                         ("A-01", "B-02", "B-02"))
        self.assertTrue(v["mismatch"])
        self.assertEqual(v["location_slot_id"], "B-02")
        self.assertEqual(self.slot("B-02")["status"], "Occupied")
        self.assertTrue(self.slot("B-02")["needs_verification"])
        self.assertEqual(self.slot("A-01")["status"], "Available")

    def test_assigned_slot_is_kept_until_verified_empty(self):
        self.enter()
        self.store.data["sensors"]["MODEL-01"].pop("A-01")  # sensor lost: emptiness unknown
        self.store.data["sensors"]["MODEL-01"].pop("B-02")
        self.see("B-02", "TN38AB1234")
        self.assertEqual(self.slot("A-01")["status"], "Reserved")
        self.see("A-01", None, occupied=False)
        self.assertEqual(self.slot("A-01")["status"], "Available")

    def test_single_or_weak_observation_changes_nothing(self):
        self.enter()
        self.see("B-02", "TN38AB1234", times=2)
        self.see("B-02", "TN38AB1234", confidence=0.2)
        self.assertEqual(self.slot("B-02")["status"], "Available")

    def test_unidentified_car_is_flagged_when_ambiguous(self):
        self.enter()
        self.enter("TN38CD5678")
        self.sensor("C-01", True)
        self.assertTrue(self.slot("C-01")["needs_verification"])
        self.assertFalse(any(v.get("actual_slot_id") for v in self.store.data["visits"].values()))

    def test_taking_anothers_slot_reallocates_them(self):
        a, b = self.enter(), self.enter("TN38CD5678")
        taken = b["visit"]["assigned_slot_id"]
        self.assertEqual(self.see(taken, "TN38AB1234")["conflict"], "camera_sensor_disagree")
        self.sensor(taken, False, times=1)
        self.store.data["sensors"]["MODEL-01"].pop(taken)
        self.store.data["camera_streaks"]["MODEL-01"].pop(taken)
        self.see(taken, "TN38AB1234")
        v = self.by_token(b["qr_token"]).json()
        self.assertNotIn(v["assigned_slot_id"], (None, taken))
        self.assertEqual(self.by_token(a["qr_token"]).json()["actual_slot_id"], taken)

    def test_exit_needs_camera_and_empty_slot(self):
        r = self.enter()
        self.sensor("A-01", True)
        self.see("A-01", "TN38AB1234")
        self.assertFalse(self.leave("TN38AB1234")["completed"])
        self.assertEqual(self.slot("A-01")["status"], "Occupied")
        self.sensor("A-01", False)
        self.assertEqual(self.slot("A-01")["status"], "Available")
        self.assertEqual(self.by_token(r["qr_token"]).status_code, 404)
        self.assertEqual(self.store.data["visits"][r["visit"]["visit_id"]]["status"], "completed")

    def test_empty_sensor_alone_does_not_end_session(self):
        r = self.enter()
        self.sensor("A-01", True)
        self.sensor("A-01", False)
        self.assertEqual(self.by_token(r["qr_token"]).json()["status"], "parked")
        self.assertFalse(self.leave("TN38AB1234", confidence=0.3)["matched"])
        self.assertTrue(self.leave("TN38AB1234")["completed"])

    def test_operator_cancel_and_manual_allocation(self):
        v = self.enter()["visit"]
        url = f"/api/v1/operator/visits/{v['visit_id']}"
        h = {"X-Operator-Key": OP}
        self.assertEqual(self.api.post(url + "/allocate", json={"slot_id": "C-02"}, headers=h).json()
                         ["assigned_slot_id"], "C-02")
        self.assertEqual(self.slot("A-01")["status"], "Available")
        self.assertEqual(self.api.post(url + "/cancel", headers=h).status_code, 200)
        self.assertEqual(self.slot("C-02")["status"], "Available")

    def test_devices_need_key(self):
        r = self.api.post("/api/v1/detection/sensors",
                          json={"facility_id": "MODEL-01", "slot_id": "A-01", "occupied": True})
        self.assertEqual(r.status_code, 401)


if __name__ == "__main__":
    unittest.main()
