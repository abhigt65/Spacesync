from fastapi import APIRouter, Depends

from ..models import DetectionResult, DetectionUpdate
from ..security import verify_detector
from ..services import detection as svc

router = APIRouter(prefix="/detection", tags=["detection"],
                   dependencies=[Depends(verify_detector)])


@router.post("/updates", response_model=DetectionResult)
def receive(body: DetectionUpdate):
    """Called by the YOLO/OpenCV service. Auth: header X-Detector-Key."""
    return svc.process_detection(body)
