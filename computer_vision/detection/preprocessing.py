"""Frame validation, resizing, and optional privacy face blurring."""

from __future__ import annotations

import threading
from typing import Any

import cv2
import numpy as np

_cascade_lock = threading.Lock()
_cascade_checked = False
_face_cascade: Any | None = None


def _get_face_cascade() -> Any | None:
    global _face_cascade, _cascade_checked
    if _cascade_checked:
        return _face_cascade
    with _cascade_lock:
        if not _cascade_checked:
            _cascade_checked = True
            cascade_cls = getattr(cv2, "CascadeClassifier", None)
            cv_data = getattr(cv2, "data", None)
            haarcascades = getattr(cv_data, "haarcascades", None)
            if cascade_cls is not None and haarcascades:
                xml = haarcascades + "haarcascade_frontalface_default.xml"
                clf = cascade_cls(xml)
                if not clf.empty():
                    _face_cascade = clf
    return _face_cascade


def is_face_blur_available() -> bool:
    return _get_face_cascade() is not None


def validate_frame(frame: np.ndarray | None) -> np.ndarray:
    """Validate that a frame is a non-empty 3-channel uint8 BGR image."""
    if frame is None or not isinstance(frame, np.ndarray):
        raise ValueError("Frame must be a numpy ndarray.")
    if frame.ndim != 3 or frame.shape[2] != 3 or frame.shape[0] == 0 or frame.shape[1] == 0:
        raise ValueError(f"Expected non-empty HxWx3 BGR frame, got shape {frame.shape}.")
    return frame


def resize_frame(
    frame: np.ndarray,
    max_width: int | None = None,
    max_height: int | None = None,
) -> np.ndarray:
    """Aspect-preserving downscale without unnecessary copies when already within bounds."""
    h, w = frame.shape[:2]
    scale = 1.0
    if max_width and w > max_width:
        scale = min(scale, max_width / float(w))
    if max_height and h > max_height:
        scale = min(scale, max_height / float(h))
    if scale >= 0.999:
        return frame
    new_w = max(2, int(round(w * scale)) & ~1)
    new_h = max(2, int(round(h * scale)) & ~1)
    return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)


def blur_faces(frame: np.ndarray, copy: bool = False) -> np.ndarray:
    """Best-effort frontal-face privacy blurring via OpenCV Haar cascade.

    Does NOT perform facial identity recognition. Side profiles, occluded faces,
    and small distant faces may not be detected.
    """
    cascade = _get_face_cascade()
    if cascade is None:
        return frame
    out = frame.copy() if copy else frame
    gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
    faces = cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(24, 24))
    for x, y, w, h in faces:
        roi = out[y : y + h, x : x + w]
        if roi.size == 0:
            continue
        k = max(15, (min(w, h) // 3) | 1)
        out[y : y + h, x : x + w] = cv2.GaussianBlur(roi, (k, k), 0)
    return out


def preprocess_frame(
    frame: np.ndarray,
    *,
    max_width: int | None = None,
    max_height: int | None = None,
    apply_face_blur: bool = False,
) -> np.ndarray:
    """Validate, optionally resize, and optionally blur frontal faces."""
    out = validate_frame(frame)
    out = resize_frame(out, max_width=max_width, max_height=max_height)
    if apply_face_blur:
        out = blur_faces(out, copy=False)
    return out
