"""Webcam / IP camera -> OCR -> SpaceSync backend. NOT yet tested with real cameras.

    set DETECTOR_API_KEY=...            (PowerShell: $env:DETECTOR_API_KEY="...")
    python -m scripts.camera_worker entry --camera-id CAM-ENTRY --source 0
    python -m scripts.camera_worker exit  --camera-id CAM-EXIT  --source 1
    python -m scripts.camera_worker inner --camera-id CAM-INNER --source rtsp://... --rois rois.json

rois.json maps slot ids to pixel boxes: {"A-01": [x, y, width, height]}.
The inner camera only reports a slot when it can READ a plate there. An overhead
camera usually cannot; slot occupancy then comes from the sensors.
"""
import argparse
import json
import os
import time
import urllib.request
import uuid

from app.services.plate_recognition import detect_plate_with_confidence

AGREEING_FRAMES = 3


def post(base: str, path: str, body: dict) -> None:
    request = urllib.request.Request(
        f"{base}/api/v1/detection/{path}", data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Detector-Key": os.environ["DETECTOR_API_KEY"]})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            result = json.load(response)
            if result.get("qr_token"):  # open this link to see the driver's session
                print("Driver link:", f"{os.environ.get('APP_URL', 'http://localhost:5173')}/find#t={result['qr_token']}")
            print(path, "ok")
    except OSError as error:
        print(path, "failed:", error)


def main() -> None:
    import cv2

    args = argparse.ArgumentParser()
    args.add_argument("role", choices=["entry", "exit", "inner"])
    args.add_argument("--camera-id", required=True)
    args.add_argument("--facility-id", default="MODEL-01")
    args.add_argument("--source", default="0")
    args.add_argument("--rois")
    args.add_argument("--backend", default="http://127.0.0.1:8000")
    a = args.parse_args()
    if a.role == "inner" and not a.rois:
        args.error("inner needs --rois")
    rois = json.load(open(a.rois)) if a.rois else {None: None}
    capture = cv2.VideoCapture(int(a.source) if a.source.isdigit() else a.source)
    history: dict = {}
    reported: dict = {}
    heartbeat = 0.0
    while True:
        ok, frame = capture.read()
        if time.time() - heartbeat > 15:
            post(a.backend, "updates", {"camera_id": a.camera_id, "facility_id": a.facility_id,
                                        "camera_status": "online" if ok else "offline"})
            heartbeat = time.time()
        if not ok:
            time.sleep(2)
            capture.open(int(a.source) if a.source.isdigit() else a.source)
            continue
        for slot_id, box in rois.items():
            image = frame if box is None else frame[box[1]:box[1] + box[3], box[0]:box[0] + box[2]]
            found = detect_plate_with_confidence(cv2.imencode(".jpg", image)[1].tobytes())
            seen = history.setdefault(slot_id, [])
            seen.append(found)
            del seen[:-AGREEING_FRAMES]
            if len(seen) < AGREEING_FRAMES or not all(seen) or len({s["registration_number"] for s in seen}) != 1:
                continue
            plate, confidence = seen[0]["registration_number"], min(s["confidence"] for s in seen)
            if a.role == "inner":
                post(a.backend, "observations", {"facility_id": a.facility_id, "slot_id": slot_id, "occupied": True,
                                                 "registration_number": plate, "confidence": confidence})
            elif reported.get(plate, 0) < time.time() - 60:
                reported[plate] = time.time()
                post(a.backend, a.role, {"event_id": uuid.uuid4().hex, "facility_id": a.facility_id,
                                         "registration_number": plate, "confidence": confidence,
                                         **({"camera_id": a.camera_id} if a.role == "entry" else {})})
        time.sleep(1)


if __name__ == "__main__":
    main()
