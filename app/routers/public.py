from typing import Annotated, Optional

from fastapi import APIRouter, Query

from ..deps import IdPath, User
from ..models import ID_PATTERN, SlotOut, SlotStatus
from ..services import slots as slot_svc

router = APIRouter(tags=["public"])


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/me")
def me(user: User):
    return {"uid": user.uid, "email": user.email, "role": user.role}


@router.get("/slots", response_model=list[SlotOut])
def list_slots(
    facility_id: Annotated[Optional[str], Query(pattern=ID_PATTERN)] = None,
    zone: Annotated[Optional[str], Query(max_length=20)] = None,
    status: Optional[SlotStatus] = None,
):
    """Public, PII-free listing with live-derived status."""
    return slot_svc.list_slots(facility_id, zone, status)


@router.get("/slots/{slot_id}", response_model=SlotOut)
def get_slot(slot_id: IdPath):
    return slot_svc.to_out(slot_svc.get_slot(slot_id))


@router.get("/facilities/{facility_id}/availability")
def availability(facility_id: IdPath):
    return slot_svc.compute_summary(facility_id)
