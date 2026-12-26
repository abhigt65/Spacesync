import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from firebase_admin import db
from firebase_admin import exceptions as fb_exceptions

from .background import demo_sweeper_loop, sweeper_loop
from .config import get_settings
from .errors import AppError
from .firebase_client import init_firebase
from .routers import admin, allocations, bookings, demo, detection, guest, public, vehicles, visits

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("parkvision")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if s.parking_mode.lower() == "firebase":
        init_firebase()
        if not s.detector_key_list:
            log.warning("DETECTOR_API_KEYS not set: /detection/updates will reject all requests")
        task = asyncio.create_task(sweeper_loop())
    else:
        log.info("ParkVision is running in DEMO mode; Firebase and physical hardware are not used")
        task = asyncio.create_task(demo_sweeper_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


settings = get_settings()
app = FastAPI(
    title="Spacesync API", version="1.0.0", lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None, openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Detector-Key", "X-ParkVision-Guest",
                   "X-Operator-Key", "X-Visit-Token"],
)


@app.middleware("http")
async def keep_live_database_apis_disabled_in_demo(request: Request, call_next):
    """Demo mode must never accidentally fall through to Firebase-backed APIs."""
    path = request.url.path
    if (get_settings().parking_mode.lower() != "firebase"
            and path.startswith("/api/v1/")
            and not path.startswith("/api/v1/demo/")
            and path not in ("/api/v1/vehicles/detect-number-plate", "/api/v1/system", "/api/v1/health")):
        return JSONResponse(status_code=503, content={"error": {
            "code": "demo_mode", "message": "Firebase-backed API is disabled while ParkVision is in Demo mode."}})
    return await call_next(request)

for r in (public.router, vehicles.router, bookings.router, allocations.router, guest.router, admin.router, detection.router, demo.router,
          visits.public, visits.devices, visits.operator):
    app.include_router(r, prefix="/api/v1")


def _err(status: int, code: str, message: str, headers=None) -> JSONResponse:
    return JSONResponse(status_code=status, headers=headers,
                        content={"error": {"code": code, "message": message}})


@app.exception_handler(AppError)
async def app_error(_: Request, exc: AppError):
    return _err(exc.status_code, exc.code, exc.message, exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    details = [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]}
               for e in exc.errors()]
    return JSONResponse(status_code=422, content={"error": {
        "code": "validation_error", "message": "Invalid request data", "details": details}})


@app.exception_handler(db.TransactionAbortedError)
async def tx_aborted(_: Request, exc: Exception):
    return _err(409, "busy", "The resource is busy, please retry")


@app.exception_handler(fb_exceptions.FirebaseError)
async def firebase_error(_: Request, exc: Exception):
    log.error("Firebase error: %s", exc)
    return _err(503, "database_unavailable", "Database temporarily unavailable")


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error")
    return _err(500, "internal_error", "Internal server error")  # no internals leaked
