# Spacesync build and test status

## Included
- Existing React + Vite + Tailwind pages, FastAPI services, and Firebase Realtime Database integration.
- QR entry route at `/allocate`: scanning the printed URL opens Auto Park and Manual Park choices without assigning a slot.
- Guest auto/manual allocation backed by Firebase vehicle and booking records; slot reservation remains an atomic Firebase transaction.
- Manual layout uses the existing CCTV panel and slot-grid components. Only live Available slots can be selected.
- Confirmed allocations open Live Parking with the selected bay and animated indoor route. Find My Vehicle and Booking load the current browser guest's Firebase allocation/booking records.
- The dashboard has a prominent Auto Park button that opens the guest allocation flow.
- The Firebase Web SDK subscribes to public Realtime Database slot changes; FastAPI remains the only writer for reservations.
- API and Firebase frontend configuration instructions are in `README.md`.

## Integration requirements
- The registered `parkvision-809bc` Web App config is in ignored `.env.local`; customer allocation requires no email/password sign-in.
- Configure backend Firebase credentials and database URL in `.env`; the existing Firebase rules keep private records inaccessible to clients.
- Seed facilities and slots with the admin API. Existing records without a `floor` use the simulator's zone labels as a display fallback.
- The current layout has no facility geometry metadata. Auto Park approximates nearest using zone A/B/C order and the existing slot grid.
- Physical arrival/departure detection still requires a configured camera/YOLO detector. Without it, a reservation can be canceled or expires normally; a confirmed parked session is closed by the existing unpark/detection flow.
- Guest allocations use a random browser-held capability header; admin endpoints continue to require verified Firebase Auth admin claims.
- The QR image must be generated from the deployed HTTPS URL and physically placed at the entrance.

## Checks
- `npm run build`: passed (Vite production build, 1,598 modules).
- `py -m compileall -q app scripts tests`: passed.
- Allocation request validation: automatic and manual request models passed.
- `python -m unittest discover -s tests`: 8 allocation and guest-access tests passed, including Auto/Manual selection, unavailable/full handling, duplicate-claim rejection, guest token privacy, and admin route separation.
- The transaction unit test uses a fake Firebase reference. Multi-device concurrency, the live Firebase project, QR redirect on a deployed mobile URL, and camera departure detection still need end-to-end verification.

## Run locally (Windows PowerShell)
1. Backend terminal: `cd parkvision`, activate the Python virtual environment, install `requirements.txt`, configure backend `.env`, then run `uvicorn app.main:app --reload --port 8000`.
2. Frontend terminal: `cd parkvision`, run `npm install`, copy `.env.frontend.example` to `.env.local`, fill in Firebase web app values, then run `npm run dev`.
3. Open `http://localhost:5173/allocate?facility_id=MALL-01`. For a phone on the same LAN, use the host machine's LAN IP and allow the dev server through the firewall; public phone camera deployments should use HTTPS.
