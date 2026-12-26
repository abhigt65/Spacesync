import re
from enum import Enum
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

ID_PATTERN = r"^[A-Za-z0-9_-]{1,40}$"  # also guarantees Firebase-safe keys (no . $ # [ ] /)
IdStr = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
ZoneStr = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9_-]{1,20}$")]
NameStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class StrictModel(BaseModel):
    """Reject unknown fields, e.g. anyone trying to submit an rtsp_url."""
    model_config = ConfigDict(extra="forbid")


# ---------- Enums ----------
class SlotStatus(str, Enum):
    AVAILABLE = "Available"
    OCCUPIED = "Occupied"
    RESERVED = "Reserved"
    UNKNOWN = "Unknown"


class PhysicalStatus(str, Enum):
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    UNKNOWN = "unknown"


class VehicleType(str, Enum):
    CAR = "car"
    MOTORCYCLE = "motorcycle"
    VAN = "van"
    TRUCK = "truck"
    BUS = "bus"
    OTHER = "other"


class BookingStatus(str, Enum):
    ACTIVE = "active"
    IN_USE = "in_use"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class CameraStatus(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    UNKNOWN = "unknown"


# ---------- Facilities / slots ----------
class NavigationLayout(StrictModel):
    zone_order: list[ZoneStr] = Field(min_length=1, max_length=10)
    entrance_zone: ZoneStr
    aisle_start_x: float = Field(ge=0)
    ramp_x: float = Field(ge=0)
    aisle_y: float = Field(ge=0)
    floor_spacing: float = Field(gt=0)
    slot_center_x: float = Field(ge=0)
    column_spacing: float = Field(gt=0)
    bay_approach_offset: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_connected_layout(self):
        if len(set(self.zone_order)) != len(self.zone_order):
            raise ValueError("zone_order cannot contain duplicates")
        if self.entrance_zone not in self.zone_order:
            raise ValueError("entrance_zone must be present in zone_order")
        if self.ramp_x <= self.aisle_start_x:
            raise ValueError("ramp_x must be beyond the entrance along the aisle")
        return self


class FacilityCreate(StrictModel):
    facility_id: IdStr
    name: NameStr
    navigation_layout: Optional[NavigationLayout] = None


class SlotCreate(StrictModel):
    slot_id: IdStr
    facility_id: IdStr
    zone: ZoneStr
    camera_id: Optional[IdStr] = None
    floor: Optional[NameStr] = None
    row: Optional[int] = Field(default=None, ge=0, le=1)
    column: Optional[int] = Field(default=None, ge=0, le=5)


class AllocationCreate(StrictModel):
    facility_id: IdStr
    registration_number: str = Field(max_length=30)
    vehicle_type: VehicleType = VehicleType.CAR
    slot_id: Optional[IdStr] = None

    @field_validator("registration_number")
    @classmethod
    def normalise(cls, v: str) -> str:
        v = re.sub(r"[\s-]", "", v).upper()
        if not _REG_RE.match(v):
            raise ValueError("registration_number must be 4-15 letters/digits")
        return v


class SlotStatusUpdate(StrictModel):
    status: SlotStatus


class SlotOut(BaseModel):
    slot_id: str
    facility_id: str
    zone: str
    floor: Optional[str] = None
    row: Optional[int] = None
    column: Optional[int] = None
    status: SlotStatus
    is_demo: bool = False
    physical_status: PhysicalStatus = PhysicalStatus.UNKNOWN
    reserved_until: Optional[int] = None  # epoch ms
    updated_at: Optional[int] = None
    needs_verification: bool = False


# ---------- Vehicles ----------
_REG_RE = re.compile(r"^[A-Z0-9]{4,15}$")


class VehicleCreate(StrictModel):
    registration_number: str = Field(max_length=30)
    vehicle_type: VehicleType

    @field_validator("registration_number")
    @classmethod
    def normalise(cls, v: str) -> str:
        v = re.sub(r"[\s-]", "", v).upper()
        if not _REG_RE.match(v):
            raise ValueError("registration_number must be 4-15 letters/digits")
        return v


class VehicleOut(BaseModel):
    vehicle_id: str
    registration_number: str
    vehicle_type: VehicleType
    created_at: int


class ParkRequest(StrictModel):
    slot_id: IdStr


# ---------- Clearly labeled, in-memory smart-parking simulation ----------
class DemoSlotCandidate(StrictModel):
    slot_id: IdStr
    distance_units: float = Field(ge=0)


class DemoEntryCreate(StrictModel):
    registration_number: str = Field(max_length=30)
    confidence: float = Field(ge=0.0, le=1.0)
    camera_event_id: str = Field(min_length=8, max_length=80)
    vehicle_type: VehicleType = VehicleType.CAR
    manual_confirmation: bool = False

    @field_validator("registration_number")
    @classmethod
    def normalise_demo_plate(cls, value: str) -> str:
        value = re.sub(r"[\s-]", "", value).upper()
        if not _REG_RE.match(value):
            raise ValueError("registration_number must be 4-15 letters/digits")
        return value


class DemoEntryConfirm(StrictModel):
    registration_number: str = Field(max_length=30)
    vehicle_type: VehicleType = VehicleType.CAR

    @field_validator("registration_number")
    @classmethod
    def normalise_confirmed_plate(cls, value: str) -> str:
        value = re.sub(r"[\s-]", "", value).upper()
        if not _REG_RE.match(value):
            raise ValueError("registration_number must be 4-15 letters/digits")
        return value


class DemoAllocate(StrictModel):
    request_id: str = Field(min_length=8, max_length=80)
    candidates: list[DemoSlotCandidate] = Field(min_length=1, max_length=36)


class DemoQRConsume(DemoAllocate):
    token: str = Field(min_length=32, max_length=128)


class DemoSensorEvent(StrictModel):
    event_id: str = Field(min_length=8, max_length=80)
    session_id: str = Field(min_length=8, max_length=80)
    slot_id: IdStr
    sensor_id: IdStr = "DEMO-SENSOR"
    occupied: bool


class DemoExitCameraEvent(StrictModel):
    event_id: str = Field(min_length=8, max_length=80)
    registration_number: str = Field(max_length=30)
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("registration_number")
    @classmethod
    def normalise_exit_plate(cls, value: str) -> str:
        value = re.sub(r"[\s-]", "", value).upper()
        if not _REG_RE.match(value):
            raise ValueError("registration_number must be 4-15 letters/digits")
        return value


class SessionOut(BaseModel):
    session_id: str
    vehicle_id: str
    registration_number: str
    slot_id: str
    facility_id: str
    zone: str
    floor: Optional[str] = None
    entry_time: int
    exit_time: Optional[int] = None
    status: str


class LocationOut(BaseModel):
    vehicle_id: str
    registration_number: str
    parked: bool
    slot_id: Optional[str] = None
    facility_id: Optional[str] = None
    zone: Optional[str] = None
    floor: Optional[str] = None
    row: Optional[int] = None
    column: Optional[int] = None
    entry_time: Optional[int] = None
    vehicle_type: Optional[VehicleType] = None
    session_active: bool = False
    navigation_route: Optional[dict] = None


# ---------- Bookings ----------
class BookingCreate(StrictModel):
    slot_id: IdStr
    vehicle_id: Optional[IdStr] = None
    duration_minutes: Optional[int] = Field(default=None, ge=5)


class BookingOut(BaseModel):
    booking_id: str
    slot_id: str
    facility_id: str
    zone: str
    floor: Optional[str] = None
    row: Optional[int] = None
    column: Optional[int] = None
    allocation_method: Optional[str] = None
    user_id: str
    vehicle_id: Optional[str] = None
    registration_number: Optional[str] = None
    vehicle_type: Optional[VehicleType] = None
    status: BookingStatus
    created_at: int
    expires_at: int
    ended_at: Optional[int] = None
    navigation_route: Optional[dict] = None


class AllocationOut(BookingOut):
    registration_number: str
    vehicle_type: VehicleType = VehicleType.CAR
    guest_session_id: Optional[str] = None
    navigation_route: Optional[dict] = None


# ---------- CCTV / detector ----------
class CameraRegister(StrictModel):  # deliberately NO url / credential fields
    camera_id: IdStr
    facility_id: IdStr
    name: Optional[NameStr] = None
    role: Optional[str] = Field(default=None, pattern="^(entrance|inner|exit)$")


class CameraOut(BaseModel):
    camera_id: str
    facility_id: str
    name: Optional[str] = None
    role: Optional[str] = None
    status: CameraStatus
    last_heartbeat: Optional[int] = None


class DetectionItem(StrictModel):
    slot_id: IdStr
    occupied: Optional[bool] = None  # null => detector cannot tell => Unknown
    confidence: float = Field(ge=0.0, le=1.0)


class DetectionUpdate(StrictModel):
    camera_id: IdStr
    facility_id: IdStr
    camera_status: CameraStatus
    timestamp: Optional[int] = Field(default=None, ge=0)  # epoch ms of the frame
    detections: list[DetectionItem] = Field(default_factory=list, max_length=500)


class DetectionResult(BaseModel):
    applied: int = 0
    unchanged: int = 0
    ignored: int = 0
    set_unknown: int = 0
    rejected: list[str] = []
