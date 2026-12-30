"""Single shared YOLO ObjectDetector registry with safe hot-switching."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

from backend.app.core.config import get_settings
from computer_vision.detection.detector import ModelLoadError, ObjectDetector

logger = logging.getLogger(__name__)

# Pretrained catalog candidates users can switch to when placed in models/weights/
KNOWN_MODEL_CATALOG = [
    {"weights_name": "yolo11n.pt", "architecture": "YOLO11-Nano", "recommended_for": "CPU / 4 GB VRAM"},
    {"weights_name": "yolov8n.pt", "architecture": "YOLOv8-Nano", "recommended_for": "CPU / 4 GB VRAM baseline"},
    {"weights_name": "yolo11s.pt", "architecture": "YOLO11-Small", "recommended_for": "GPU (higher accuracy)"},
    {"weights_name": "yolov8s.pt", "architecture": "YOLOv8-Small", "recommended_for": "GPU baseline"},
]


class DetectorRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._detector: ObjectDetector | None = None

    def get_detector(self, *, auto_load: bool = True) -> ObjectDetector:
        with self._lock:
            if self._detector is None:
                s = get_settings()
                self._detector = ObjectDetector(
                    weights_path=Path(s.model_weights),
                    confidence=s.confidence_threshold,
                    imgsz=s.image_size,
                    device=s.device,
                )
            det = self._detector
        if auto_load and not det.loaded and det.load_error is None:
            try:
                det.load()
            except ModelLoadError:
                pass
        return det

    def ensure_loaded(self) -> ObjectDetector:
        det = self.get_detector(auto_load=False)
        if not det.loaded:
            det.load()
        return det

    def switch_model(self, weights_name: str, *, device: str | None = None) -> dict[str, Any]:
        clean = Path(weights_name).name
        if not clean.endswith(".pt"):
            raise ValueError("Only .pt Ultralytics model weights are supported.")
        s = get_settings()
        target = Path(s.models_dir) / clean
        if not target.is_file() and clean not in {m["weights_name"] for m in KNOWN_MODEL_CATALOG}:
            raise FileNotFoundError(
                f"Model weights '{clean}' not found in {s.models_dir}. "
                "Place the .pt file there before switching."
            )
        cur = self.get_detector(auto_load=False)
        new_det = ObjectDetector(
            weights_path=target,
            confidence=cur.confidence,
            imgsz=cur.imgsz,
            device=device or s.device,
            class_filter=cur.class_filter,
        )
        new_det.load()
        with self._lock:
            self._detector = new_det
        return new_det.metadata()

    def list_available(self) -> list[dict[str, Any]]:
        s = get_settings()
        models_dir = Path(s.models_dir)
        installed = {p.name: p.stat().st_size for p in models_dir.glob("*.pt")} if models_dir.is_dir() else {}
        cur = self.get_detector(auto_load=False)
        cur_name = cur.weights_path.name

        seen: set[str] = set()
        items: list[dict[str, Any]] = []
        for entry in KNOWN_MODEL_CATALOG:
            name = entry["weights_name"]
            seen.add(name)
            size_bytes = installed.get(name)
            items.append(
                {
                    **entry,
                    "installed": size_bytes is not None,
                    "size_mb": round(size_bytes / (1024 * 1024), 2) if size_bytes else None,
                    "active": name == cur_name,
                    "weights_path": str(models_dir / name),
                }
            )
        for name, size_bytes in sorted(installed.items()):
            if name not in seen:
                items.append(
                    {
                        "weights_name": name,
                        "architecture": Path(name).stem,
                        "recommended_for": "Custom local weight",
                        "installed": True,
                        "size_mb": round(size_bytes / (1024 * 1024), 2),
                        "active": name == cur_name,
                        "weights_path": str(models_dir / name),
                    }
                )
        return items


detector_registry = DetectorRegistry()
