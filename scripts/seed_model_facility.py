"""Create the 8-slot miniature model. Adds only what is missing.

    python -m scripts.seed_model_facility
Slots start as Unknown until a sensor or the inner camera reports them.
"""
from app.errors import Conflict
from app.firebase_client import init_firebase
from app.models import CameraRegister, FacilityCreate, NavigationLayout, SlotCreate
from app.services import detection, slots
from app.services.navigation import DEMO_NAVIGATION_LAYOUT

FACILITY = "MODEL-01"
ZONES = {"A": 3, "B": 3, "C": 2}


def seed() -> None:
    def add(fn, data):
        try:
            fn(data)
        except Conflict:
            pass

    add(slots.create_facility, FacilityCreate(facility_id=FACILITY, name="SpaceSync 8-slot model",
                                              navigation_layout=NavigationLayout(**DEMO_NAVIGATION_LAYOUT)))
    for camera_id, role in (("CAM-ENTRY", "entrance"), ("CAM-INNER", "inner"), ("CAM-EXIT", "exit")):
        add(detection.register_camera, CameraRegister(camera_id=camera_id, facility_id=FACILITY,
                                                      name=f"{role.title()} camera", role=role))
    for zone, count in ZONES.items():
        for n in range(1, count + 1):
            add(slots.create_slot, SlotCreate(slot_id=f"{zone}-{n:02d}", facility_id=FACILITY, zone=zone,
                                              camera_id="CAM-INNER", floor="Ground", row=0, column=n - 1))


if __name__ == "__main__":
    init_firebase()
    seed()
    print("Model facility ready:", FACILITY)
