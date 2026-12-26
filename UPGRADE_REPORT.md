# SpaceSync upgrade report (26 Dec 2026)

## Start it (Windows PowerShell, from the `parkvision` folder)

One-time setup:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
npm install
python -c "import secrets; print(secrets.token_urlsafe(48))"   # run twice: device key, staff key
```

Add to `.env`: `DETECTOR_API_KEYS=<device key>` and `OPERATOR_API_KEYS=<staff key>` (keep `PARKING_MODE=firebase`).
Add to `.env.local`: `VITE_FACILITY_ID=MODEL-01`. Then create the 8-slot model (writes to your Firebase):

```powershell
python -m scripts.seed_model_facility
```

Backend (terminal 1), one instance only:

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000
```

Frontend (terminal 2): `npm run dev`, then open http://localhost:5173

First test: Staff console > enter both keys > **All sensors empty** > type a plate > **Car arrives** >
pick a slot > **Sensor: occupied** > **Camera sees plate in slot** > **Car at exit** > **Sensor: empty**.
Readings expire after `CAMERA_TIMEOUT_SECONDS` (60), so sensors must keep reporting.

## Files
**New:** `app/services/visits.py`, `app/routers/visits.py`, `scripts/seed_model_facility.py`,
`scripts/camera_worker.py`, `tests/test_auto_flow.py`, `tests/fake_db.py`, `requirements-dev.txt`,
`src/site.js`, `src/staff.js`, `src/components/{IsoGarage,Devices,Events}.jsx`,
`src/pages/{Vehicles,FindSession,Operator}.jsx`.

**Modified:** `app/{main,config,security,models}.py`, `app/services/{slots,detection}.py`, `database.rules.json`,
`.env.example`, `.gitignore`, `index.html`, `tailwind.config.js`, `src/{App.jsx,api.js,index.css}`,
`src/context/ParkingContext.jsx`, `src/components/{Layout,CctvPanel,SlotGrid}.jsx`,
`src/pages/{Dashboard,LiveParking,Activity}.jsx`.

**Removed:** `src/components/StatCard.jsx`, `ActivityList.jsx`; the fake REC/clock/scan-line, "sensor feed
active" text and moving decorative car; the duplicate Auto Park / Park buttons on the dashboard.
If you copy over your old folder, delete those two component files yourself.

## Preserved
Existing API endpoints, bookings, allocations, guest sessions, admin routes, demo workflow, and the
routes `/allocate`, `/park`, `/booking`. Those three screens are browser simulators, so they now open only
in demo mode; in Firebase mode they redirect to `/find`. A printed entrance QR pointing at `/allocate`
will therefore land on `/find`.

## New features
Automatic entry and nearest-slot allocation, low-confidence review, QR sessions (only a hash is stored),
assigned / actual / verified slot tracking, wrong-slot correction, two-condition exit, isometric Live
Parking, private vehicle list, public plate-free history, staff console with test events.

## Still needs hardware
Entrance, inner and exit cameras; 8 occupancy sensors; a controller that POSTs to `/detection/sensors`
with the `X-Detector-Key` header. No entrance display screen is built: the QR shows in the staff console,
and the camera worker prints the driver link. A phone needs the site on your LAN IP or a deployed HTTPS URL.

## Still needs AI work
- `camera_worker.py` has never been run against a camera. OCR was not installed or tested here.
- There is no trained vehicle, plate-crop or slot detection model. The worker reads text in the frame or in
  fixed slot boxes.
- An overhead camera usually cannot read plates. Without a plate, a filled slot is matched to a car only if
  exactly one car is waiting (shown orange, unconfirmed); otherwise it is flagged unidentified. Plan for a
  camera angle that sees plates, or accept staff verification.

## Firebase changes
New nodes: `visits`, `open_visits`, `qr_sessions`, `detection_events`, `sensors`, `camera_streaks`,
`activity_log` (all private). Slots gain `needs_verification`; cameras gain `role`.
Deploy the new indexes: `firebase deploy --only database`.

## API (all under `/api/v1`)
| Endpoint | Auth |
|---|---|
| `GET /system`, `GET /facilities/{id}/status` | public |
| `GET /visit` | `X-Visit-Token` |
| `POST /detection/entry`, `observations`, `sensors`, `exit` | `X-Detector-Key` |
| `GET /operator/facilities/{id}/visits`; `POST /operator/visits/{id}/confirm`, `allocate`, `cancel`, `qr` | `X-Operator-Key` |

## Test results
- Backend: 44 tests pass (31 existing + 13 new), using an in-memory database.
- `npm run build` passes.
- Browser (Chromium, in-memory database): main pages at desktop or phone width, staff console flow,
  demo park > find > complete; no page script errors.
- **Not tested:** your live Firebase project, real cameras/sensors, OCR, multiple backend instances,
  a real phone scanning the QR.

## Other limits
Find My Vehicle opens from the QR only; public plate search would expose other drivers' locations.
Event processing is serialised inside one backend process.
