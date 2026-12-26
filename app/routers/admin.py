from fastapi import APIRouter

from ..background import run_maintenance
from ..deps import Admin, IdPath
from ..models import (CameraOut, CameraRegister, FacilityCreate, NavigationLayout, SlotCreate, SlotOut,
                      SlotStatusUpdate)
from ..services import detection as det_svc
from ..services import slots as slot_svc

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/facilities", status_code=201)
def create_facility(body: FacilityCreate, _: Admin):
    return slot_svc.create_facility(body)


@router.patch("/facilities/{facility_id}/navigation-layout")
def update_navigation_layout(facility_id: IdPath, body: NavigationLayout, _: Admin):
    return slot_svc.set_facility_navigation(facility_id, body)


@router.post("/slots", response_model=SlotOut, status_code=201)
def create_slot(body: SlotCreate, _: Admin):
    return slot_svc.to_out(slot_svc.create_slot(body))


@router.patch("/slots/{slot_id}/status", response_model=SlotOut)
def set_status(slot_id: IdPath, body: SlotStatusUpdate, _: Admin):
    """Manual override of physical availability (Available / Occupied / Unknown)."""
    return slot_svc.admin_set_status(slot_id, body.status)


@router.post("/cameras", response_model=CameraOut, status_code=201)
def register_camera(body: CameraRegister, _: Admin):
    return det_svc.register_camera(body)


@router.get("/cameras", response_model=list[CameraOut])
def list_cameras(_: Admin):
    return det_svc.list_cameras()   # id / facility / health only - never URLs or credentials


@router.post("/maintenance/run")
def run_now(_: Admin):
    return run_maintenance()
