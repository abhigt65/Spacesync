from fastapi import APIRouter, File, HTTPException, UploadFile

from ..deps import Customer, IdPath
from ..models import LocationOut, ParkRequest, SessionOut, VehicleCreate, VehicleOut
from ..services import vehicles as svc
from ..services.plate_recognition import detect_plate_with_confidence

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.post("/detect-number-plate")
async def detect_number_plate(file: UploadFile = File(...)):
    """Read an Indian-style vehicle registration from a webcam image.

    The result is a suggestion only; the driver must verify it before parking.
    """
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload an image")
    image_bytes = await file.read()
    if not image_bytes or len(image_bytes) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image is empty or larger than 8 MB")
    try:
        result = detect_plate_with_confidence(image_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        # Keep implementation details out of the API response.
        raise HTTPException(status_code=503, detail="Number plate recognition is unavailable") from exc
    if not result:
        return {"success": False, "message": "Number plate not detected. Move closer, improve lighting, and try again."}
    return {"success": True, "vehicle_number": result["registration_number"],
            "confidence": result["confidence"]}


@router.post("", response_model=VehicleOut, status_code=201)
def register(body: VehicleCreate, user: Customer):
    return svc.register_vehicle(user, body)


@router.get("", response_model=list[VehicleOut])
def mine(user: Customer):
    return svc.list_vehicles(user)


@router.get("/parked", response_model=list[LocationOut])
def my_parked(user: Customer):
    """Where are all of my vehicles right now?"""
    return svc.my_parked_vehicles(user)


@router.delete("/{vehicle_id}", status_code=204)
def delete(vehicle_id: IdPath, user: Customer):
    svc.delete_vehicle(user, vehicle_id)


@router.post("/{vehicle_id}/park", response_model=SessionOut, status_code=201)
def park(vehicle_id: IdPath, body: ParkRequest, user: Customer):
    return svc.park_vehicle(user, vehicle_id, body.slot_id)


@router.post("/{vehicle_id}/unpark", response_model=SessionOut)
def unpark(vehicle_id: IdPath, user: Customer):
    return svc.unpark_vehicle(user, vehicle_id)


@router.get("/{vehicle_id}/location", response_model=LocationOut)
def location(vehicle_id: IdPath, user: Customer):
    return svc.location_for(svc.get_authorized(user, vehicle_id))
