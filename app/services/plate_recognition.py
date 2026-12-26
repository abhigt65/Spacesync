"""Camera-image number plate OCR for the Spacesync demo.

This reads text from an uploaded image. It is not FASTag integration and it does
not guarantee a legally accurate registration; the user must confirm the result.
"""
import re
from functools import lru_cache

@lru_cache(maxsize=1)
def _reader():
    # The model is loaded only on the first scan, not during API startup.
    import easyocr

    return easyocr.Reader(["en"], gpu=False)


def detect_plate_with_confidence(image_bytes: bytes) -> dict | None:
    # Keep FastAPI startup independent from optional, heavyweight OCR packages.
    # The vehicle-detection endpoint reports its own 503 if they are not installed.
    import cv2
    import numpy as np

    array = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("The uploaded file is not a readable image")

    # Upscale small webcam captures and improve contrast before OCR.
    height, width = image.shape[:2]
    if max(height, width) < 1600:
        scale = min(2.0, 1600 / max(height, width))
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)

    results = _reader().readtext(gray, detail=1, paragraph=False)
    # Prefer a complete plate from one OCR region so its confidence applies to
    # the plate itself, rather than unrelated text elsewhere in the frame.
    pattern = re.compile(r"[A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{1,4}")
    confidences = []
    for item in results:
        compact = re.sub(r"[^A-Z0-9]", "", str(item[1]).upper())
        confidence = float(item[2])
        match = pattern.search(compact)
        if match:
            return {"registration_number": match.group(0), "confidence": confidence}
        confidences.append(confidence)

    # Some OCR models split a plate across adjacent boxes. In that case use
    # the least confident region as a conservative confidence estimate.
    combined = re.sub(r"[^A-Z0-9]", "", " ".join(str(item[1]) for item in results).upper())
    match = pattern.search(combined)
    if not match:
        return None
    return {"registration_number": match.group(0), "confidence": min(confidences, default=0.0)}


def detect_plate(image_bytes: bytes) -> str | None:
    """Backward-compatible plate-only helper for existing callers."""
    result = detect_plate_with_confidence(image_bytes)
    return result["registration_number"] if result else None
