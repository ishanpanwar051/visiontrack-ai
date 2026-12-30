"""Ultralytics YOLO object detector wrapper with single-model thread safety."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .constants import SUPPORTED_CLASSES, resolve_class_ids
from .preprocessing import validate_frame

logger = logging.getLogger(__name__)


class ModelLoadError(RuntimeError):
    """Raised when YOLO weights fail to load or initialize."""


@dataclass(slots=True)
class Detection:
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2
    confidence: float
    class_id: int
    class_name: str

    @property
    def center(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) * 0.5, (y1 + y2) * 0.5)

    @property
    def footpoint(self) -> tuple[float, float]:
        x1, _y1, x2, y2 = self.bbox
        return ((x1 + x2) * 0.5, y2)

    def to_dict(self) -> dict[str, Any]:
        return {
            "bbox": [round(v, 2) for v in self.bbox],
            "confidence": round(self.confidence, 4),
            "class_id": self.class_id,
            "class_name": self.class_name,
        }


@dataclass(slots=True)
class DetectionResult:
    detections: list[Detection] = field(default_factory=list)
    inference_ms: float = 0.0
    device: str = "cpu"
    frame_shape: tuple[int, int] = (0, 0)  # (height, width)
    raw_boxes: Any = None


def resolve_device(requested: str = "auto") -> str:
    """Resolve torch inference device safely ('auto', 'cpu', 'cuda', 'cuda:0')."""
    req = (requested or "auto").strip().lower()
    if req == "cpu":
        return "cpu"
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda:0" if req in ("auto", "cuda") else req
    except Exception:
        pass
    if req.startswith("cuda"):
        logger.warning("Requested device '%s' unavailable; falling back to CPU.", req)
    return "cpu"


class ObjectDetector:
    """Thread-safe pretrained YOLO detector shared across live streams and video jobs."""

    def __init__(
        self,
        weights_path: str | Path = "models/weights/yolo11n.pt",
        confidence: float = 0.35,
        imgsz: int = 640,
        device: str = "auto",
        class_filter: list[str] | None = None,
    ) -> None:
        self.weights_path = Path(weights_path)
        self.confidence = float(np.clip(confidence, 0.01, 0.99))
        self.imgsz = int(max(160, min(1280, imgsz)))
        self.requested_device = device
        self.device = resolve_device(device)
        self.class_filter = class_filter
        self._class_ids = resolve_class_ids(class_filter)
        self._lock = threading.Lock()
        self._model: Any = None
        self.loaded: bool = False
        self.load_error: str | None = None
        self.model_version: str = "unknown"
        self.architecture: str = self.weights_path.stem

    def load(self) -> None:
        """Load pretrained YOLO weights from disk (or download via Ultralytics if missing)."""
        with self._lock:
            try:
                import ultralytics
                from ultralytics import YOLO

                self.weights_path.parent.mkdir(parents=True, exist_ok=True)
                target = str(self.weights_path)
                # Ensure Ultralytics receives the exact target path under models/weights/
                self._model = YOLO(target)
                self.device = resolve_device(self.requested_device)
                if self.device != "cpu":
                    self._model.to(self.device)
                self.model_version = f"ultralytics-{ultralytics.__version__}"
                self.architecture = self.weights_path.stem
                self.loaded = True
                self.load_error = None
                logger.info(
                    "Loaded YOLO model '%s' on device '%s' (%s).",
                    self.weights_path,
                    self.device,
                    self.model_version,
                )
            except Exception as exc:
                self._model = None
                self.loaded = False
                self.load_error = f"Failed to load model '{self.weights_path}': {exc}"
                logger.exception(self.load_error)
                raise ModelLoadError(self.load_error) from exc

    def update_config(
        self,
        *,
        confidence: float | None = None,
        imgsz: int | None = None,
        class_filter: list[str] | None = None,
    ) -> None:
        with self._lock:
            if confidence is not None:
                self.confidence = float(np.clip(confidence, 0.01, 0.99))
            if imgsz is not None:
                self.imgsz = int(max(160, min(1280, imgsz)))
            if class_filter is not None:
                self.class_filter = class_filter
                self._class_ids = resolve_class_ids(class_filter)

    def predict(
        self,
        frame: np.ndarray,
        *,
        confidence: float | None = None,
        imgsz: int | None = None,
        class_filter: list[str] | None = None,
    ) -> DetectionResult:
        """Run single-frame YOLO object detection."""
        validate_frame(frame)
        if not self.loaded or self._model is None:
            raise ModelLoadError(self.load_error or "Model is not loaded.")

        conf = float(np.clip(confidence, 0.01, 0.99)) if confidence is not None else self.confidence
        size = int(max(160, min(1280, imgsz))) if imgsz is not None else self.imgsz
        cids = resolve_class_ids(class_filter) if class_filter is not None else self._class_ids
        use_half = self.device.startswith("cuda")

        t0 = time.perf_counter()
        with self._lock:
            results = self._model.predict(
                source=frame,
                conf=conf,
                imgsz=size,
                classes=cids,
                device=self.device,
                half=use_half,
                verbose=False,
            )
        inference_ms = (time.perf_counter() - t0) * 1000.0

        detections: list[Detection] = []
        raw_boxes = None
        if results:
            boxes = results[0].boxes
            raw_boxes = boxes
            if boxes is not None and len(boxes) > 0:
                xyxy_arr = boxes.xyxy.cpu().numpy()
                conf_arr = boxes.conf.cpu().numpy()
                cls_arr = boxes.cls.cpu().numpy().astype(int)
                for xyxy, score, cid in zip(xyxy_arr, conf_arr, cls_arr):
                    cname = SUPPORTED_CLASSES.get(int(cid))
                    if cname is None:
                        continue
                    x1, y1, x2, y2 = (float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3]))
                    detections.append(
                        Detection(
                            bbox=(x1, y1, x2, y2),
                            confidence=float(score),
                            class_id=int(cid),
                            class_name=cname,
                        )
                    )

        h, w = frame.shape[:2]
        return DetectionResult(
            detections=detections,
            inference_ms=inference_ms,
            device=self.device,
            frame_shape=(h, w),
            raw_boxes=raw_boxes,
        )

    def metadata(self) -> dict[str, Any]:
        return {
            "model_name": self.weights_path.name,
            "architecture": self.architecture,
            "version": self.model_version,
            "weights_path": str(self.weights_path),
            "loaded": self.loaded,
            "load_error": self.load_error,
            "device": self.device,
            "confidence_threshold": self.confidence,
            "image_size": self.imgsz,
            "supported_classes": list(SUPPORTED_CLASSES.values()),
            "class_filter": self.class_filter or list(SUPPORTED_CLASSES.values()),
            "trained_or_finetuned": False,
            "note": "Pretrained Ultralytics COCO weights (no custom fine-tuning claimed).",
        }
