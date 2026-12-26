from fastapi import APIRouter, Query

from ..deps import Customer, IdPath
from ..models import BookingCreate, BookingOut
from ..services import bookings as svc

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post("", response_model=BookingOut, status_code=201)
def create(body: BookingCreate, user: Customer):
    return svc.create_booking(user, body)


@router.get("/summary")
def summary(user: Customer):
    return svc.active_booking_summary(user)


@router.get("", response_model=list[BookingOut])
def list_mine(user: Customer, include_all: bool = Query(False, alias="all")):
    return svc.list_bookings(user, include_all)


@router.get("/{booking_id}", response_model=BookingOut)
def get(booking_id: IdPath, user: Customer):
    return svc.get_booking(user, booking_id)


@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel(booking_id: IdPath, user: Customer):
    return svc.cancel_booking(user, booking_id)
