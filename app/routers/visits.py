"""Endpoints of the automatic flow. Devices use X-Detector-Key, staff X-Operator-Key,
drivers the X-Visit-Token taken from their QR code."""
import re
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Header
from pydantic import Field, field_validator

from ..config import get_settings
from ..deps import IdPath
from ..errors import Unauthorized
from ..models import IdStr, StrictModel, VehicleType
from ..security import verify_detector, verify_operator
from ..services import visits as svc


def _plate(value: str) -> str:
    value = re.sub(r"[\s-]", "", value).upper()
    if not re.fullmatch(r"[A-Z0-9]{4,15}", value):
        raise ValueError("registration_number must be 4-15 letters/digits")
    return value


class Plate(StrictModel):
    registration_number: str = Field(max_length=30)
    _norm = field_validator("registration_number")(_plate)


class EntryEvent(Plate):
    event_id: IdStr
    facility_id: IdStr
    camera_id: IdStr
    confidence: float = Field(ge=0, le=1)
    vehicle_type: VehicleType = VehicleType.CAR
    is_test: bool = False


class ExitEvent(Plate):
    event_id: IdStr
    facility_id: IdStr
    confidence: float = Field(ge=0, le=1)


class Observation(StrictModel):
    facility_id: IdStr
    slot_id: IdStr
    occupied: bool
    confidence: float = Field(ge=0, le=1)
    registration_number: Optional[str] = Field(default=None, max_length=30)

    @field_validator("registration_number")
    @classmethod
    def norm(cls, v):
        return _plate(v) if v else None


class SensorReading(StrictModel):
    facility_id: IdStr
    slot_id: IdStr
    occupied: bool


class ManualAllocation(StrictModel):
    slot_id: Optional[IdStr] = None


public = APIRouter(tags=["site"])
devices = APIRouter(prefix="/detection", tags=["devices"], dependencies=[Depends(verify_detector)])
operator = APIRouter(prefix="/operator", tags=["operator"], dependencies=[Depends(verify_operator)])


@public.get("/system")
def system():
    return {"mode": "firebase" if get_settings().parking_mode.lower() == "firebase" else "demo"}


@public.get("/facilities/{facility_id}/status")
def status(facility_id: IdPath):
    return svc.site_status(facility_id)


@public.get("/visit")
def my_visit(x_visit_token: Annotated[Optional[str], Header()] = None):
    if not x_visit_token or len(x_visit_token) > 100 or not x_visit_token.isascii():
        raise Unauthorized("Scan your parking QR code to open this session")
    return svc.view(svc.visit_for_token(x_visit_token))


@devices.post("/entry")
def entry(body: EntryEvent):
    return svc.entry(**body.model_dump(mode="json"))


@devices.post("/observations")
def observation(body: Observation):
    return svc.observation(**body.model_dump())


@devices.post("/sensors")
def sensor(body: SensorReading):
    return svc.sensor_reading(**body.model_dump())


@devices.post("/exit")
def exit_event(body: ExitEvent):
    return svc.exit_detection(**body.model_dump())


@operator.get("/facilities/{facility_id}/visits")
def visits(facility_id: IdPath):
    return [svc.view(v) for v in svc.facility_visits(facility_id)[:200]]


@operator.post("/visits/{visit_id}/confirm")
def confirm(visit_id: IdPath, body: Plate):
    return svc.confirm(visit_id, body.registration_number)


@operator.post("/visits/{visit_id}/allocate")
def allocate(visit_id: IdPath, body: ManualAllocation):
    return svc.manual_allocate(visit_id, body.slot_id)


@operator.post("/visits/{visit_id}/cancel")
def cancel(visit_id: IdPath):
    return svc.cancel(visit_id)


@operator.post("/visits/{visit_id}/qr")
def qr(visit_id: IdPath):
    return svc.reissue_qr(visit_id)
