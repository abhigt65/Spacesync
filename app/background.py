import asyncio
import logging

from .config import get_settings
from .services import bookings, demo_workflow, detection

log = logging.getLogger(__name__)


def run_maintenance() -> dict:
    if get_settings().parking_mode.lower() != "firebase":
        return {"expired_demo_sessions": demo_workflow.workflow.sweep_expired()}
    return {"expired_bookings": bookings.release_expired_bookings(),
            "stale_cameras": detection.mark_stale_cameras(),
            "expired_demo_sessions": demo_workflow.workflow.sweep_expired()}


async def sweeper_loop() -> None:
    interval = get_settings().expiry_sweep_interval_seconds
    if interval <= 0:
        return
    while True:
        try:
            await asyncio.to_thread(run_maintenance)   # safe on multiple instances (atomic guards)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Maintenance sweep failed")
        await asyncio.sleep(interval)


async def demo_sweeper_loop() -> None:
    """Expire only in-memory demo sessions; never call Firebase maintenance."""
    interval = get_settings().expiry_sweep_interval_seconds
    if interval <= 0:
        return
    while True:
        try:
            demo_workflow.workflow.sweep_expired()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Demo session sweep failed")
        await asyncio.sleep(interval)
