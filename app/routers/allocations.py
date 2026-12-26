from fastapi import APIRouter

from ..deps import Customer, IdPath
from ..models import AllocationCreate, AllocationOut
from ..services import allocations as svc

router = APIRouter(prefix="/allocations", tags=["allocations"])


@router.post("", response_model=AllocationOut, status_code=201)
def create(body: AllocationCreate, user: Customer):
    return svc.allocate(user, body)


@router.get("/mine", response_model=list[AllocationOut])
def mine(user: Customer):
    return svc.my_allocations(user)


@router.post("/{booking_id}/release", response_model=AllocationOut)
def release(booking_id: IdPath, user: Customer):
    return svc.release(user, booking_id)
