from fastapi import APIRouter

from ..services.guest_sessions import create_guest_session

router = APIRouter(prefix="/guest-sessions", tags=["guest sessions"])


@router.post("", status_code=201)
def create():
    """Issue a random guest capability; only its hash is persisted in Firebase."""
    return create_guest_session()
