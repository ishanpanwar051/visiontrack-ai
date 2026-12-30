"""Unified multi-object tracker interface supporting ByteTrack and BoT-SORT.

Uses Ultralytics' standalone BYTETracker and BOTSORT implementations per camera/session
so a single shared YOLO ObjectDetector can serve multiple streams without duplicating
model weights in memory.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from types import SimpleNamespace
from typing import Any

import numpy as np

from computer_vision.detection.constants import SUPPORTED_CLASSES
from computer_vision.detection.detector import DetectionResult

logger = logging.getLogger(__name__)


class _DetBoxAdapter:
    """Minimal Boxes-compatible wrapper so standalone Ultralytics trackers accept Detection lists."""

    def __init__(
        self,
        xyxy: np.ndarray,
        conf: np.ndarray,
        cls: np.ndarray,
        orig_shape: tuple[int, int] = (360, 640),
    ) -> None:
        self.xyxy = np.asarray(xyxy, dtype=np.float32).reshape((-1, 4))
        self.conf = np.asarray(conf, dtype=np.float32).reshape((-1,))
        self.cls = np.asarray(cls, dtype=np.float32).reshape((-1,))
        self.orig_shape = orig_shape

    @property
    def xywh(self) -> np.ndarray:
        if len(self.xyxy) == 0:
            return np.zeros((0, 4), dtype=np.float32)
        w = self.xyxy[:, 2] - self.xyxy[:, 0]
        h = self.xyxy[:, 3] - self.xyxy[:, 1]
        cx = self.xyxy[:, 0] + w * 0.5
        cy = self.xyxy[:, 1] + h * 0.5
        return np.stack([cx, cy, w, h], axis=1)

    @property
    def xywhr(self) -> np.ndarray:
        return self.xywh

    def __len__(self) -> int:
        return len(self.conf)

    def __getitem__(self, idx: Any) -> _DetBoxAdapter:
        return _DetBoxAdapter(self.xyxy[idx], self.conf[idx], self.cls[idx], self.orig_shape)


def _to_tracker_boxes(det_result: DetectionResult) -> _DetBoxAdapter:
    if not det_result.detections:
        return _DetBoxAdapter(
            np.zeros((0, 4), dtype=np.float32),
            np.zeros((0,), dtype=np.float32),
            np.zeros((0,), dtype=np.float32),
            det_result.frame_shape or (360, 640),
        )
    xyxy = np.array([d.bbox for d in det_result.detections], dtype=np.float32)
    conf = np.array([d.confidence for d in det_result.detections], dtype=np.float32)
    cls = np.array([d.class_id for d in det_result.detections], dtype=np.float32)
    return _DetBoxAdapter(xyxy, conf, cls, det_result.frame_shape or (360, 640))


def _parse_tracks_output(outputs: np.ndarray | None) -> list[dict[str, Any]]:
    if outputs is None or len(outputs) == 0:
        return []
    parsed: list[dict[str, Any]] = []
    for row in outputs:
        if len(row) < 7:
            continue
        x1, y1, x2, y2, tid, score, cid = row[:7]
        cid_int = int(cid)
        cname = SUPPORTED_CLASSES.get(cid_int, f"class_{cid_int}")
        parsed.append(
            {
                "track_id": int(tid),
                "bbox": (float(x1), float(y1), float(x2), float(y2)),
                "confidence": float(score),
                "class_id": cid_int,
                "class_name": cname,
            }
        )
    return parsed


class BaseTracker(ABC):
    """Interface for switchable multi-object tracking algorithms."""

    name: str = "base"

    @abstractmethod
    def update(self, det_result: DetectionResult, frame: np.ndarray) -> list[dict[str, Any]]:
        """Update tracker state from detections and return tracked observations."""

    @abstractmethod
    def reset(self) -> None:
        """Reset all track identities and Kalman filter states."""

    def update_thresholds(self, confidence: float) -> None:
        """Update tracker thresholds dynamically from user confidence without resetting IDs."""


def _compute_thresholds(confidence: float) -> tuple[float, float, float]:
    high = float(max(0.15, min(0.85, confidence)))
    low = float(max(0.05, min(0.20, confidence * 0.4)))
    new = float(max(high, min(0.90, high + 0.05)))
    return high, low, new


class ByteTrackAdapter(BaseTracker):
    """Ultralytics standalone BYTETracker adapter."""

    name = "bytetrack"

    def __init__(self, fps: float = 25.0, confidence: float = 0.25) -> None:
        self.fps = max(1, round(fps))
        high, low, new = _compute_thresholds(confidence)
        self._args = SimpleNamespace(
            tracker_type="bytetrack",
            track_high_thresh=high,
            track_low_thresh=low,
            new_track_thresh=new,
            track_buffer=max(25, round(self.fps * 1.5)),
            match_thresh=0.8,
            fuse_score=True,
        )
        self._tracker = self._build()

    def update_thresholds(self, confidence: float) -> None:
        high, low, new = _compute_thresholds(confidence)
        self._args.track_high_thresh = high
        self._args.track_low_thresh = low
        self._args.new_track_thresh = new

    def _build(self) -> Any:
        from ultralytics.trackers.byte_tracker import BYTETracker

        return BYTETracker(args=self._args)

    def update(self, det_result: DetectionResult, frame: np.ndarray) -> list[dict[str, Any]]:
        boxes = _to_tracker_boxes(det_result)
        out = self._tracker.update(boxes, img=frame)
        return _parse_tracks_output(out)

    def reset(self) -> None:
        self._tracker = self._build()


class BoTSORTAdapter(BaseTracker):
    """Ultralytics standalone BoT-SORT adapter (GMC disabled by default for CPU efficiency)."""

    name = "botsort"

    def __init__(self, fps: float = 25.0, gmc_method: str = "none", confidence: float = 0.25) -> None:
        self.fps = max(1, round(fps))
        high, low, new = _compute_thresholds(confidence)
        self._args = SimpleNamespace(
            tracker_type="botsort",
            track_high_thresh=high,
            track_low_thresh=low,
            new_track_thresh=new,
            track_buffer=max(25, round(self.fps * 1.5)),
            match_thresh=0.8,
            fuse_score=True,
            gmc_method=gmc_method,
            proximity_thresh=0.5,
            appearance_thresh=0.25,
            with_reid=False,
            model="auto",
        )
        self._tracker = self._build()

    def update_thresholds(self, confidence: float) -> None:
        high, low, new = _compute_thresholds(confidence)
        self._args.track_high_thresh = high
        self._args.track_low_thresh = low
        self._args.new_track_thresh = new

    def _build(self) -> Any:
        from ultralytics.trackers.bot_sort import BOTSORT

        return BOTSORT(args=self._args)

    def update(self, det_result: DetectionResult, frame: np.ndarray) -> list[dict[str, Any]]:
        boxes = _to_tracker_boxes(det_result)
        out = self._tracker.update(boxes, img=frame)
        return _parse_tracks_output(out)

    def reset(self) -> None:
        self._tracker = self._build()


def create_tracker(
    tracker_name: str = "bytetrack",
    *,
    fps: float = 25.0,
    confidence: float = 0.25,
) -> BaseTracker:
    key = (tracker_name or "bytetrack").strip().lower()
    if key == "botsort":
        return BoTSORTAdapter(fps=fps, confidence=confidence)
    return ByteTrackAdapter(fps=fps, confidence=confidence)
