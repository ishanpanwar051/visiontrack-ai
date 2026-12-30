"""Unit tests for detection preprocessing, class resolution, error handling, and real model output."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from computer_vision.detection.constants import SUPPORTED_CLASSES, resolve_class_ids
from computer_vision.detection.detector import ModelLoadError, ObjectDetector
from computer_vision.detection.preprocessing import blur_faces, preprocess_frame, validate_frame


def test_supported_classes_contains_all_required_fifteen() -> None:
    names = set(SUPPORTED_CLASSES.values())
    required = {
        "person",
        "car",
        "motorcycle",
        "bicycle",
        "bus",
        "truck",
        "train",
        "traffic light",
        "dog",
        "cat",
        "chair",
        "backpack",
        "handbag",
        "bottle",
        "laptop",
        "cell phone",
    }
    assert required.issubset(names)
    assert resolve_class_ids(["Mobile phone", "person"]) == [67, 0]


def test_preprocessing_validation_resize_and_blur() -> None:
    with pytest.raises(ValueError):
        validate_frame(None)
    with pytest.raises(ValueError):
        validate_frame(np.zeros((10, 10), dtype=np.uint8))

    img = np.full((720, 1280, 3), 120, dtype=np.uint8)
    out = preprocess_frame(img, max_width=640, max_height=360, apply_face_blur=True)
    assert out.shape == (360, 640, 3)
    # Smoke-check blur helper directly
    assert blur_faces(out, copy=True).shape == out.shape


def test_missing_or_corrupt_weights_raises_model_load_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "corrupt.pt"
    bad_file.write_bytes(b"not a valid checkpoint")
    det = ObjectDetector(weights_path=bad_file, device="cpu")
    with pytest.raises(ModelLoadError):
        det.load()
    assert not det.loaded
    assert det.load_error is not None
    with pytest.raises(ModelLoadError):
        det.predict(np.zeros((320, 320, 3), dtype=np.uint8))


def test_real_yolo_inference_schema_when_weights_present() -> None:
    w = Path("models/weights/yolo11n.pt")
    if not w.is_file():
        pytest.skip("yolo11n.pt not yet downloaded locally.")
    det = ObjectDetector(weights_path=w, confidence=0.25, imgsz=320, device="auto")
    det.load()
    frame = np.zeros((360, 640, 3), dtype=np.uint8)
    res = det.predict(frame)
    assert res.inference_ms > 0.0
    assert res.frame_shape == (360, 640)
    for d in res.detections:
        assert 0.0 <= d.confidence <= 1.0
        assert d.class_name in SUPPORTED_CLASSES.values()
        x1, y1, x2, y2 = d.bbox
        assert x2 >= x1 and y2 >= y1
