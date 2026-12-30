"""Pixel-to-meter camera calibration (2-point reference line or 4-point homography).

Real-world speed accuracy depends strongly on camera angle, lens distortion,
planar road assumptions, and bounding-box footpoint localization. Uncalibrated
cameras MUST report speed as unavailable rather than guessing from pixels.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

UNCALIBRATED_MESSAGE = "Speed estimation unavailable: Camera calibration required."
CALIBRATION_LIMITATION_NOTE = (
    "Approximate ground-plane speed based on footpoint displacement. "
    "Accuracy is affected by perspective distortion, camera tilt, lens distortion, "
    "occlusion, and bounding-box jitter."
)


@dataclass
class CameraCalibration:
    mode: str = "none"  # "none" | "reference_line" | "homography"
    reference_points: list[tuple[float, float]] = field(default_factory=list)
    distance_meters: float | None = None
    world_points: list[tuple[float, float]] = field(default_factory=list)  # meters for homography
    homography_matrix: list[list[float]] | None = None
    speed_limit_kmh: float = 60.0
    notes: str = ""
    _meters_per_pixel: float | None = field(default=None, init=False, repr=False)
    _H: np.ndarray | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        self._recompute()

    def _recompute(self) -> None:
        self._meters_per_pixel = None
        self._H = None
        if self.mode == "reference_line":
            if len(self.reference_points) == 2 and self.distance_meters and self.distance_meters > 0:
                p1, p2 = self.reference_points[0], self.reference_points[1]
                px_dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
                if px_dist > 1e-3:
                    self._meters_per_pixel = float(self.distance_meters) / px_dist
        elif self.mode == "homography":
            if self.homography_matrix is not None:
                mat = np.array(self.homography_matrix, dtype=np.float64)
                if mat.shape == (3, 3):
                    self._H = mat
            elif len(self.reference_points) == 4 and len(self.world_points) == 4:
                src = np.array(self.reference_points, dtype=np.float32)
                dst = np.array(self.world_points, dtype=np.float32)
                H = cv2.getPerspectiveTransform(src, dst)
                self._H = H.astype(np.float64)
                self.homography_matrix = self._H.tolist()

    @property
    def is_calibrated(self) -> bool:
        return (self.mode == "reference_line" and self._meters_per_pixel is not None) or (
            self.mode == "homography" and self._H is not None
        )

    @property
    def meters_per_pixel(self) -> float | None:
        return self._meters_per_pixel

    def project_to_meters(self, point: tuple[float, float]) -> tuple[float, float] | None:
        if self._H is None:
            return None
        vec = np.array([[[point[0], point[1]]]], dtype=np.float64)
        out = cv2.perspectiveTransform(vec, self._H)
        return (float(out[0, 0, 0]), float(out[0, 0, 1]))

    def distance_in_meters(
        self,
        p1: tuple[float, float],
        p2: tuple[float, float],
        frame_size: tuple[int, int] | None = None,
    ) -> float | None:
        """Convert displacement between two points into approximate meters.

        If points are normalized in [0, 1], callers should supply consistent coordinate space
        matching the calibration points (by default pixel coordinates or normalized coordinates).
        """
        if not self.is_calibrated:
            return None
        if self.mode == "reference_line" and self._meters_per_pixel is not None:
            return math.hypot(p2[0] - p1[0], p2[1] - p1[1]) * self._meters_per_pixel
        if self.mode == "homography" and self._H is not None:
            w1 = self.project_to_meters(p1)
            w2 = self.project_to_meters(p2)
            if w1 is None or w2 is None:
                return None
            return math.hypot(w2[0] - w1[0], w2[1] - w1[1])
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "is_calibrated": self.is_calibrated,
            "reference_points": [list(p) for p in self.reference_points],
            "distance_meters": self.distance_meters,
            "world_points": [list(p) for p in self.world_points],
            "homography_matrix": self.homography_matrix,
            "meters_per_pixel": self._meters_per_pixel,
            "speed_limit_kmh": self.speed_limit_kmh,
            "notes": self.notes,
            "message": CALIBRATION_LIMITATION_NOTE if self.is_calibrated else UNCALIBRATED_MESSAGE,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CameraCalibration:
        if not data:
            return cls()
        ref = [(float(p[0]), float(p[1])) for p in (data.get("reference_points") or [])]
        world = [(float(p[0]), float(p[1])) for p in (data.get("world_points") or [])]
        return cls(
            mode=str(data.get("mode") or "none"),
            reference_points=ref,
            distance_meters=float(data["distance_meters"]) if data.get("distance_meters") is not None else None,
            world_points=world,
            homography_matrix=data.get("homography_matrix"),
            speed_limit_kmh=float(data.get("speed_limit_kmh") or 60.0),
            notes=str(data.get("notes") or ""),
        )
