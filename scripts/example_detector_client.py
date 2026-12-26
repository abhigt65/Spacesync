"""Shows the payload the future YOLO/OpenCV service must POST.
RTSP URLs/credentials stay in the detector's own environment; they are never sent here.
    BACKEND_URL=http://localhost:8000 DETECTOR_API_KEY=... python scripts/example_detector_client.py"""
import json
import os
import time
import urllib.request

payload = {
    "camera_id": "CAM-A1",
    "facility_id": "MALL-01",
    "camera_status": "online",                 # online | offline | unknown
    "timestamp": int(time.time() * 1000),       # frame time, epoch ms
    "detections": [
        {"slot_id": "A-01", "occupied": True, "confidence": 0.93},
        {"slot_id": "A-02", "occupied": False, "confidence": 0.88},
        {"slot_id": "A-03", "occupied": None, "confidence": 0.0},   # can't tell -> Unknown
    ],
}
req = urllib.request.Request(
    os.environ.get("BACKEND_URL", "http://localhost:8000") + "/api/v1/detection/updates",
    data=json.dumps(payload).encode(), method="POST",
    headers={"Content-Type": "application/json", "X-Detector-Key": os.environ["DETECTOR_API_KEY"]},
)
print(urllib.request.urlopen(req, timeout=10).read().decode())
