"""Bounded per-object trajectory history, movement direction, dwell, and stationary checks."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Any

_DIRECTIONS = ("E", "SE", "S", "SW", "W", "NW", "N", "NE")


def angle_to_compass(dx: float, dy: float, min_dist: float = 4.0) -> str:
    """Convert image-plane delta (x right, y down) to 8-way compass label."""
    if math.hypot(dx, dy) < min_dist:
        return "stationary"
    angle_deg = math.degrees(math.atan2(dy, dx)) % 360.0
    idx = int(((angle_deg + 22.5) % 360.0) // 45.0)
    return _DIRECTIONS[idx]


def angle_deg_between(dx: float, dy: float) -> float:
    return math.degrees(math.atan2(dy, dx)) % 360.0


def angular_difference_deg(a: float, b: float) -> float:
    diff = abs(a - b) % 360.0
    return 360.0 - diff if diff > 180.0 else diff


@dataclass
class TrackState:
    track_id: int
    class_name: str
    class_id: int
    bbox: tuple[float, float, float, float]
    confidence: float
    first_seen_ts: float
    last_seen_ts: float
    lost_frames: int = 0
    max_history: int = 60
    history: deque[tuple[float, float, float]] = field(init=False)  # (x, y, timestamp)
    speed_kmh: float | None = None
    direction: str = "stationary"
    direction_deg: float | None = None
    is_stationary: bool = False
    stationary_since_ts: float | None = None
    active: bool = True

    def __post_init__(self) -> None:
        self.history = deque(maxlen=self.max_history)
        fx, fy = self.footpoint
        self.history.append((fx, fy, self.last_seen_ts))

    @property
    def center(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) * 0.5, (y1 + y2) * 0.5)

    @property
    def footpoint(self) -> tuple[float, float]:
        x1, _y1, x2, y2 = self.bbox
        return ((x1 + x2) * 0.5, y2)

    @property
    def duration_seconds(self) -> float:
        return max(0.0, self.last_seen_ts - self.first_seen_ts)

    @property
    def dwell_seconds(self) -> float:
        if self.is_stationary and self.stationary_since_ts is not None:
            return max(0.0, self.last_seen_ts - self.stationary_since_ts)
        return 0.0

    def update(
        self,
        bbox: tuple[float, float, float, float],
        confidence: float,
        timestamp: float,
        *,
        stationary_epsilon_px: float = 12.0,
        stationary_seconds: float = 5.0,
    ) -> None:
        self.bbox = bbox
        self.confidence = confidence
        self.last_seen_ts = timestamp
        self.lost_frames = 0
        self.active = True
        fx, fy = self.footpoint
        self.history.append((fx, fy, timestamp))

        if len(self.history) >= 2:
            # Smooth direction over up to the last 6 samples to reduce bbox jitter
            lookback = min(len(self.history), 6)
            px, py, _ = self.history[-lookback]
            dx, dy = fx - px, fy - py
            dist = math.hypot(dx, dy)
            self.direction = angle_to_compass(dx, dy, min_dist=4.0)
            self.direction_deg = angle_deg_between(dx, dy) if dist >= 4.0 else None

            if dist < stationary_epsilon_px:
                if self.stationary_since_ts is None:
                    self.stationary_since_ts = self.history[-lookback][2]
                self.is_stationary = (timestamp - self.stationary_since_ts) >= stationary_seconds
            else:
                self.stationary_since_ts = None
                self.is_stationary = False

    def to_dict(self, include_history: bool = False) -> dict[str, Any]:
        cx, cy = self.center
        data: dict[str, Any] = {
            "track_id": self.track_id,
            "class_name": self.class_name,
            "class_id": self.class_id,
            "bbox": [round(v, 2) for v in self.bbox],
            "position": [round(cx, 1), round(cy, 1)],
            "confidence": round(self.confidence, 4),
            "duration_seconds": round(self.duration_seconds, 2),
            "dwell_seconds": round(self.dwell_seconds, 2),
            "direction": self.direction,
            "direction_deg": round(self.direction_deg, 1) if self.direction_deg is not None else None,
            "speed_kmh": round(self.speed_kmh, 1) if self.speed_kmh is not None else None,
            "is_stationary": self.is_stationary,
            "active": self.active,
            "lost_frames": self.lost_frames,
            "first_seen_ts": round(self.first_seen_ts, 3),
            "last_seen_ts": round(self.last_seen_ts, 3),
        }
        if include_history:
            data["history"] = [[round(x, 1), round(y, 1), round(t, 3)] for x, y, t in self.history]
        return data
