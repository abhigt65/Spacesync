"""Explicitly simulated smart-parking endpoints. No Firebase writes occur here."""
from fastapi import APIRouter

from ..models import DemoAllocate, DemoEntryConfirm, DemoEntryCreate, DemoExitCameraEvent, DemoQRConsume, DemoSensorEvent
from ..services import demo_workflow as svc

router = APIRouter(prefix="/demo", tags=["demo workflow"])


@router.post("/entries", status_code=201)
def create_entry(body: DemoEntryCreate):
    return svc.workflow.create_entry(body)


@router.post("/entries/{session_id}/confirm")
def confirm_entry(session_id: str, body: DemoEntryConfirm):
    return svc.workflow.confirm_entry(session_id, body)


@router.post("/entries/{session_id}/allocate")
def allocate_entry(session_id: str, body: DemoAllocate):
    return svc.workflow.allocate_entry(session_id, body)


@router.post("/qr/consume")
def consume_qr(body: DemoQRConsume):
    return svc.workflow.consume_qr(body)


@router.post("/sensors")
def sensor_event(body: DemoSensorEvent):
    return svc.workflow.sensor_event(body)


@router.post("/exit-camera")
def exit_camera_event(body: DemoExitCameraEvent):
    return svc.workflow.exit_camera_event(body)


@router.get("/state")
def state():
    return svc.workflow.state()
