# Spacesync Backend (FastAPI + Firebase Realtime Database)

## 1. Project layout
```
app/
  main.py            app, CORS, error handlers, background sweeper lifespan
  config.py          env-driven settings
  firebase_client.py Admin SDK init (credentials from env only)
  security.py        Firebase ID-token auth, admin role, detector API-key auth
  models.py          Pydantic schemas (strict: unknown fields rejected)
  services/          slots.py (state machine) · bookings.py · vehicles.py · detection.py
  routers/           public.py · vehicles.py · bookings.py · admin.py · detection.py
scripts/             set_admin.py · example_detector_client.py
database.rules.json  Firebase security rules
```

## 2. Install & run
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then edit it
```
Firebase setup (once):
1. Firebase Console → create a project → **Build → Realtime Database → Create**; copy its URL into `FIREBASE_DATABASE_URL`.
2. **Build → Authentication** → keep the configured admin sign-in provider enabled. Customer Auto Park and Manual Park use guest sessions and do not require email/password authentication.
3. **Project settings → Service accounts → Generate new private key**; save as `secrets/serviceAccountKey.json` (git-ignored) and set `FIREBASE_CREDENTIALS_FILE`. On cloud hosts use `FIREBASE_CREDENTIALS_JSON` instead.
4. Realtime Database → **Rules** → paste `database.rules.json` → Publish.
5. Generate a detector key and put it in `DETECTOR_API_KEYS`:
   `python -c "import secrets; print(secrets.token_urlsafe(48))"`

Run:
```bash
uvicorn app.main:app --reload --port 8000        # dev;  docs at http://localhost:8000/docs
uvicorn app.main:app --host 0.0.0.0 --port 8000  # prod (set APP_ENV=production: disables /docs)
```
Make your first admin (user must already exist in Firebase Auth; they must re-login afterwards):
```bash
python -m scripts.set_admin <FIREBASE_UID>
```

## 3. Slot status model (keeps booking + occupancy consistent)
Status is **derived** inside one atomic transaction, never set independently:

| Condition (priority order)                         | Status      |
|----------------------------------------------------|-------------|
| physical = occupied, or a vehicle session exists   | `Occupied`  |
| live reservation (booked, or reserved car arrived) | `Reserved`  |
| physical = available                               | `Available` |
| camera offline / never reported                    | `Unknown`   |

Only `Available` slots can be booked. Booking uses a Firebase transaction (ETag compare-and-set), so two users can never win the same slot. Camera sees the car arrive → booking `in_use`; car leaves → booking `completed`, session closed, slot `Available`.
Booking lifecycle: `active → in_use → completed`, or `active → cancelled | expired`.

## 4. API (all under `/api/v1`; timestamps are epoch milliseconds)
Auth: `Authorization: Bearer <Firebase ID token>`. Errors are always `{"error":{"code","message"}}`.

| Method & path | Auth | Purpose |
|---|---|---|
| GET `/health` | – | liveness |
| GET `/me` | user | uid / role |
| GET `/slots?facility_id=&zone=&status=` | – | all slots (no private data) |
| GET `/slots/{slot_id}` | – | one slot |
| GET `/facilities/{id}/availability` | – | counts per zone |
| PATCH `/admin/slots/{slot_id}/status` | admin | manual Available/Occupied/Unknown |
| POST `/admin/facilities` · `/admin/slots` · `/admin/cameras` | admin | set-up |
| GET `/admin/cameras` · POST `/admin/maintenance/run` | admin | camera health · force sweep |
| POST `/vehicles` · GET `/vehicles` · DELETE `/vehicles/{id}` | user | manage own vehicles |
| POST `/vehicles/{id}/park` · `/unpark` | owner | associate with slot, save entry time |
| GET `/vehicles/{id}/location` · GET `/vehicles/parked` | owner | where is my car |
| POST `/bookings` · GET `/bookings` · GET `/bookings/{id}` | user | reserve / list / view |
| POST `/bookings/{id}/cancel` | owner/admin | cancel |
| POST `/detection/updates` | `X-Detector-Key` | YOLO occupancy ingestion |

### Examples
```bash
TOKEN=<firebase-id-token>; API=http://localhost:8000/api/v1

# admin set-up
curl -X POST $API/admin/facilities -H "Authorization: Bearer $ADMIN" -H "Content-Type: application/json" \
  -d '{"facility_id":"MALL-01","name":"Central Mall"}'
curl -X POST $API/admin/cameras -H "Authorization: Bearer $ADMIN" -H "Content-Type: application/json" \
  -d '{"camera_id":"CAM-A1","facility_id":"MALL-01","name":"Zone A north"}'
curl -X POST $API/admin/slots -H "Authorization: Bearer $ADMIN" -H "Content-Type: application/json" \
  -d '{"slot_id":"A-01","facility_id":"MALL-01","zone":"A","camera_id":"CAM-A1"}'
curl -X PATCH $API/admin/slots/A-01/status -H "Authorization: Bearer $ADMIN" -H "Content-Type: application/json" \
  -d '{"status":"Available"}'

# public
curl "$API/slots?facility_id=MALL-01&status=Available"
# -> [{"slot_id":"A-01","facility_id":"MALL-01","zone":"A","status":"Available",
#      "physical_status":"available","reserved_until":null,"updated_at":1764700000000}]

# vehicle + booking
curl -X POST $API/vehicles -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"registration_number":"TN 58 AB 1234","vehicle_type":"car"}'
curl -X POST $API/bookings -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"slot_id":"A-01","vehicle_id":"VH-3F9A1C20B7D4","duration_minutes":20}'
# 201 {"booking_id":"BK-7C2E91A0D3F5","status":"active","expires_at":1764701200000,...}
# second user, same slot -> 409 {"error":{"code":"slot_unavailable","message":"Slot is not available (currently Reserved)"}}
curl -X POST $API/bookings/BK-7C2E91A0D3F5/cancel -H "Authorization: Bearer $TOKEN"

# parking + locating the car
curl -X POST $API/vehicles/VH-3F9A1C20B7D4/park -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"slot_id":"A-01"}'
curl $API/vehicles/VH-3F9A1C20B7D4/location -H "Authorization: Bearer $TOKEN"
# {"vehicle_id":"VH-...","registration_number":"TN58AB1234","parked":true,"slot_id":"A-01",
#  "facility_id":"MALL-01","zone":"A","entry_time":1764700500000}

# detector (future YOLO service)
curl -X POST $API/detection/updates -H "X-Detector-Key: $DETECTOR_KEY" -H "Content-Type: application/json" -d '{
  "camera_id":"CAM-A1","facility_id":"MALL-01","camera_status":"online","timestamp":1764700500000,
  "detections":[{"slot_id":"A-01","occupied":true,"confidence":0.93},
                {"slot_id":"A-02","occupied":null,"confidence":0.0}]}'
# {"applied":1,"unchanged":0,"ignored":0,"set_unknown":0,"rejected":[]}
```
Detector rules: unregistered camera → 404; camera/facility mismatch → 403; slot not mapped to that camera → listed in `rejected`; confidence below `DETECTION_MIN_CONFIDENCE` → ignored (last trusted state kept); `occupied:null` → `Unknown`; `camera_status` `offline`/`unknown`, or no heartbeat for `CAMERA_TIMEOUT_SECONDS`, sets that camera's slots to `Unknown` (never guessed as Available); older-than-applied frames are ignored; unknown JSON fields (e.g. `rtsp_url`) are rejected with 422.

## 5. Firebase database structure
```
facilities/{facility_id}        {facility_id, name, created_at}
cameras/{camera_id}             {camera_id, facility_id, name, status: online|offline|unknown, last_heartbeat}   # no URL/credentials, ever
slots/{slot_id}                 PRIVATE source of truth
   {slot_id, facility_id, zone, camera_id, physical_status: available|occupied|unknown,
    occupancy_source: camera|manual, detection_confidence, last_detection_at,
    booking_id, booking_in_use, reserved_until, session_id, status, created_at, updated_at}
public_slots/{slot_id}          PUBLIC projection -> frontend listens here
   {slot_id, facility_id, zone, status: Available|Occupied|Reserved|Unknown, reserved_until, updated_at}
facility_summary/{facility_id}  PUBLIC {total, available, occupied, reserved, unknown, zones:{A:{...}}, updated_at}
vehicles/{vehicle_id}           {vehicle_id, owner_uid, registration_number, vehicle_type, created_at}
vehicle_by_reg/{REG}            vehicle_id            # enforces unique registration numbers
bookings/{booking_id}           {booking_id, user_id, slot_id, facility_id, zone, vehicle_id, status, created_at, expires_at, ended_at}
parking_sessions/{session_id}   {session_id, vehicle_id, owner_uid, registration_number, slot_id, facility_id, zone, entry_time, exit_time, status: active|completed}
active_sessions/{vehicle_id}    session_id            # one active session per vehicle
```
Rules (`database.rules.json`) make everything private except `public_slots` and `facility_summary`; all writes go through this backend (Admin SDK bypasses rules), so users cannot modify data directly.

## 6. Real-time frontend (Firebase JS SDK)
```js
import { getDatabase, ref, query, orderByChild, equalTo, onValue } from "firebase/database";
const q = query(ref(getDatabase(), "public_slots"), orderByChild("facility_id"), equalTo("MALL-01"));
onValue(q, snap => render(snap.val()));                       // live slot list
onValue(ref(getDatabase(), "facility_summary/MALL-01"), s => renderCounts(s.val()));
```
Use `reserved_until` for the reservation countdown; the backend sweeper flips expired reservations back within `EXPIRY_SWEEP_INTERVAL_SECONDS`.

## 7. Security summary
- Firebase ID tokens verified server-side; admin = signed custom claim `role: admin`; all `/admin` and status overrides need it.
- Ownership enforced on vehicles/bookings/sessions (other users' resources return 404, not 403, to avoid enumeration).
- Every ID is regex-validated (also guarantees safe Firebase keys); request bodies reject unknown fields; registration numbers normalised.
- Credentials only via environment variables; `.env` and `secrets/` are git-ignored. CCTV RTSP URLs/credentials are never accepted, stored or returned by this API.
- Detector endpoint uses a separate shared secret (≥32 chars, constant-time comparison) and fails closed if none configured.
- Internal errors return a generic 500; Firebase outages return 503; details only go to server logs.

## 8. Known limits / next steps
- Add rate limiting (e.g. `slowapi` or your API gateway) in production.
- The per-user active-booking limit is checked before the slot lock, so a burst of parallel requests could slightly exceed it; the slot itself can never be double-booked.
- Debounce detections in the YOLO service (e.g. 3 consecutive frames) to avoid flicker.
- The backend cannot tell whether the car in a reserved slot is the booker's; camera arrival is assumed to be them.


## 9. Combined frontend + backend (Spacesync)

The React frontend now checks the FastAPI service through the Vite `/api` development proxy and polls
`GET /api/v1/slots?facility_id=MALL-01` every 4 seconds. When the API responds,
the Live Parking grid and dashboard counts use the backend's public slot status.
If the API is unavailable, the existing browser-based sample simulator remains
available and the sidebar shows **Demo data (API offline)**.

### Start both services (Windows PowerShell)

**Terminal 1 — backend**
```powershell
cd parkvision
py -m venv .venv
.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env: set your real Firebase database URL and service-account path/JSON.
uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — frontend**
```powershell
cd parkvision
npm install
Copy-Item .env.frontend.example .env.local
npm run dev
```
Open `http://localhost:5173`. API health: `http://localhost:8000/api/v1/health`;
interactive API docs (development): `http://localhost:8000/docs`.

### Important integration boundary

The existing dashboard and simulator read the public live slot projection
directly from Realtime Database through the Firebase Web SDK, with FastAPI
polling as a fallback. Auto Park and Manual Park write through FastAPI using
the Admin SDK and the atomic existing slot transaction. Guest sessions use a
cryptographically random browser-held capability; admin endpoints continue to
require a verified Firebase ID token and admin role.

The CCTV/YOLO detection service is also a separate producer: it must send
camera detections to `POST /api/v1/detection/updates` using `X-Detector-Key`.
The website does not itself turn a CCTV stream into detections. Real camera
hardware/YOLO processing and Firebase credentials are required for true
physical real-time occupancy. The frontend's local simulator is only sample
data and must not be presented as actual CCTV data.

### First-time Firebase data setup

Create a Firebase Realtime Database and Firebase Authentication project,
configure the backend `.env` and database rules as described above, then use
the authenticated admin setup endpoints to create a facility, cameras, and
slots. The frontend's default facility ID is `MALL-01`; change
`VITE_FACILITY_ID` in `.env.local` if your facility uses another ID.


## Animated virtual parking simulator

Open **Live Parking** to see the virtual driving lane, moving simulated vehicle, sensor indicator, animated parking-bay state changes, and live availability counters. Use **Pause / Resume** to stop or restart the background vehicle-arrival/departure simulation, and **Reset demo** to restore the seeded parking layout. The CCTV panel and moving lane are simulated visuals, not a real camera feed. The simulator updates local demo state; it should not be presented as physical sensor or production booking data.

## Camera number-plate recognition (ANPR demo)

The Vehicle Parking page includes an optional webcam capture flow. It sends a still image to `POST /api/v1/vehicles/detect-number-plate`; the FastAPI service uses EasyOCR to suggest an Indian-style registration number. The driver must verify the result before submitting the parking form. This is image-based OCR, not FASTag access, not a production-certified ANPR system, and not an automatic barrier/payment integration.

Install backend dependencies with `pip install -r requirements.txt`. EasyOCR downloads its recognition model on the first scan, so the first scan may take longer and requires internet access. Run the frontend on `localhost` and allow camera permission in the browser. The Vite development proxy forwards `/api` requests to `http://127.0.0.1:8000` by default.

## QR entrance: Auto Park and Manual Park

Encode this URL as the entrance QR code, replacing the host with the deployed HTTPS frontend (or your LAN-accessible development host):

```text
https://<your-spacesync-domain>/allocate?facility_id=MALL-01
```

Scanning the QR with the phone's camera opens the parking selection page. It does not reserve a slot. The driver enters a vehicle registration as a guest, then chooses:

- **Auto Park** asks the backend for the latest slot states and reserves the nearest available slot.
- **Manual Park** refreshes the live facility layout, lets the driver pick an Available slot, then reserves it.

Both flows use `POST /api/v1/allocations`. The backend reuses the vehicle and booking records and performs the reservation with the existing Firebase transaction, so simultaneous requests cannot reserve the same slot. A random guest capability is issued by FastAPI, saved in that browser, and stored only as a hash in Firebase. No customer email/password sign-in is used. A reservation appears as Reserved in the public slot projection and expires according to the normal booking timeout. Use `Find My Vehicle` and Booking in the same browser to retrieve or cancel it; a vehicle already detected in the slot is released by the configured camera/detector when it leaves.

### QR and Firebase frontend setup

1. The Firebase Web App is already registered. Customer Auto Park/Manual Park uses guest sessions and does not require Email/Password or anonymous Firebase Authentication.
2. The registered `parkvision-809bc` Web App values are stored in the ignored `.env.local`; for a new checkout, copy `.env.frontend.example` to `.env.local` and fill the `VITE_FIREBASE_*` values from Firebase Console → Project settings → Your apps. Set `VITE_FACILITY_ID` to the facility encoded in the QR.
3. Restart Vite after editing environment values. The frontend database URL and backend `.env` must point to the same Realtime Database. Only public Web SDK configuration goes in Vite variables; service-account credentials remain backend-only.
4. Configure each parking slot with its zone and, when known, `floor` through the existing admin slot endpoint. Existing zone labels provide a display fallback for older records without a floor field.
5. Print a QR for the URL above and place it at the entrance. Mobile phones must be able to reach the deployed frontend and API; use HTTPS for a public deployment.

The guest capability is stored in this browser so the visitor can retrieve their own allocation later; clearing browser storage loses that guest identity. Auto Park reads each facility's `navigation_layout` from Realtime Database, ranks reachable Available slots by the configured aisle/ramp path distance, and atomically tries the next candidate if a bay is claimed concurrently. Slot `row` and `column` fields define the simulator bay positions; older `A-01` style IDs are mapped to the existing two-row, six-column layout.

Configure a real facility's route geometry with the admin-only `PATCH /api/v1/admin/facilities/{facility_id}/navigation-layout` endpoint. The payload fields are `zone_order`, `entrance_zone`, `aisle_start_x`, `ramp_x`, `aisle_y`, `floor_spacing`, `slot_center_x`, `column_spacing`, and `bay_approach_offset`. These are layout units used by the virtual simulator, not metres. The built-in `MALL-01` demo facility has a marked demo route layout. The simulator draws the aisle and connected-ramp route, but this is not indoor GPS navigation; confirm the route geometry against the physical facility before using it for real drivers. Camera hardware/YOLO is still needed to change a reserved bay to physically Occupied when a vehicle arrives.

## Deploy frontend and backend from GitHub

`.github/workflows/deploy.yml` deploys the FastAPI backend to Cloud Run and the
Vite frontend to Firebase Hosting when changes are pushed to `master` (or when
manually run from the Actions tab). Firebase Hosting forwards `/api/**` to the
`parkvision-api` Cloud Run service in `us-central1`, so the browser uses the
same origin for the frontend and API.

Before the first deployment:

1. In Google Cloud project `parkvision-809bc` (or set the repository variable
   `GCP_PROJECT_ID` to another project), enable Cloud Run, Cloud Build, Artifact
   Registry, and Firebase Hosting APIs.
2. Create a deployment service account with permission to deploy Cloud Run
   services, run Cloud Build, act as the Cloud Run runtime service account, and
   deploy Firebase Hosting. Save its JSON key as the GitHub Actions secret
   `GCP_DEPLOY_CREDENTIALS_JSON`.
3. Add GitHub Actions secret `FIREBASE_DATABASE_URL` with the Realtime Database
   URL. Add `FIREBASE_ADMIN_CREDENTIALS_BASE64` with the base64-encoded Firebase
   Admin service-account JSON. For example, in PowerShell:
   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("secrets\serviceAccountKey.json"))
   ```
   Keep the generated value in GitHub Secrets; do not commit it.
4. Optionally add repository variables `VITE_FIREBASE_API_KEY`,
   `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`,
   `VITE_FIREBASE_APP_ID`, and `VITE_FIREBASE_DATABASE_URL` to enable the
   browser's Firebase realtime listener. The frontend can still poll the API
   without these values. `VITE_FACILITY_ID` defaults to `MALL-01`.

The workflow sets the backend to Firebase mode and production mode. Cloud Run
is publicly reachable so Firebase Hosting can proxy browser requests; the API
still enforces authentication and authorization on protected endpoints. Do not
put service-account credentials in frontend variables or repository files.


## Automatic parking upgrade
See `UPGRADE_REPORT.md` for setup, API and limits.
