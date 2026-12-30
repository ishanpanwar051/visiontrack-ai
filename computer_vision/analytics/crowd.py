"""Count-based crowd density classification and peak-period tracking.

NOTE: Person-count thresholding is a practical operational proxy and is NOT equivalent
to deep-learning crowd-density map regression (e.g., CSRNet) for dense occluded crowds.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from computer_vision.detection.constants import PERSON_CLASS
from computer_vision.tracking.trajectory import TrackState

CROWD_LIMITATION_NOTE = (
    "Crowd density classification uses detected person counts and configurable thresholds, "
    "not CNN density-map estimation (e.g., CSRNet). Heavy occlusion may undercount crowds."
)


@dataclass(slots=True)
class CrowdAlertEvent:
    level: str
    person_count: int
    zone_id: int | None
    zone_name: str
    timestamp: float


def classify_density(
    person_count: int,
    *,
    low_max: int = 5,
    medium_max: int = 15,
    high_max: int = 30,
) -> str:
    if person_count <= low_max:
        return "Low"
    if person_count <= medium_max:
        return "Medium"
    if person_count <= high_max:
        return "High"
    return "Critical"


class CrowdAnalyzer:
    """Computes global and zone-wise person counts, density labels, and peak buckets."""

    def __init__(
        self,
        *,
        low_max: int = 5,
        medium_max: int = 15,
        high_max: int = 30,
        alert_cooldown_seconds: float = 30.0,
        max_samples: int = 360,
    ) -> None:
        self.low_max = low_max
        self.medium_max = medium_max
        self.high_max = high_max
        self.alert_cooldown_seconds = alert_cooldown_seconds
        self.history: deque[dict[str, Any]] = deque(maxlen=max_samples)
        self.peak_count: int = 0
        self.peak_ts: float | None = None
        self.current_count: int = 0
        self.current_level: str = "Low"
        self.zone_levels: dict[int, dict[str, Any]] = {}
        self._last_alert_ts: dict[int | None, float] = {}
        self._last_sample_ts: float = -1.0

    def configure(self, *, low_max: int, medium_max: int, high_max: int) -> None:
        self.low_max = max(0, low_max)
        self.medium_max = max(self.low_max + 1, medium_max)
        self.high_max = max(self.medium_max + 1, high_max)

    def update(
        self,
        tracks: Sequence[TrackState],
        zone_person_counts: dict[int, int],
        zone_meta: dict[int, dict[str, Any]],
        timestamp: float,
    ) -> list[CrowdAlertEvent]:
        person_count = sum(1 for t in tracks if t.class_name == PERSON_CLASS)
        level = classify_density(
            person_count,
            low_max=self.low_max,
            medium_max=self.medium_max,
            high_max=self.high_max,
        )
        self.current_count = person_count
        self.current_level = level
        if person_count >= self.peak_count and person_count > 0:
            self.peak_count = person_count
            self.peak_ts = timestamp

        if self._last_sample_ts < 0 or timestamp - self._last_sample_ts >= 5.0:
            self.history.append({"timestamp": timestamp, "person_count": person_count, "level": level})
            self._last_sample_ts = timestamp

        alerts: list[CrowdAlertEvent] = []
        if level in ("High", "Critical"):
            last = self._last_alert_ts.get(None, -1e9)
            if timestamp - last >= self.alert_cooldown_seconds:
                self._last_alert_ts[None] = timestamp
                alerts.append(
                    CrowdAlertEvent(
                        level=level,
                        person_count=person_count,
                        zone_id=None,
                        zone_name="Frame",
                        timestamp=timestamp,
                    )
                )

        self.zone_levels = {}
        for zid, cnt in zone_person_counts.items():
            meta = zone_meta.get(zid, {})
            cfg = meta.get("config") or {}
            z_low = int(cfg.get("low_max", self.low_max))
            z_med = int(cfg.get("medium_max", self.medium_max))
            z_high = int(cfg.get("high_max", self.high_max))
            z_level = classify_density(cnt, low_max=z_low, medium_max=z_med, high_max=z_high)
            z_name = str(meta.get("zone_name", f"Zone {zid}"))
            self.zone_levels[zid] = {"zone_name": z_name, "person_count": cnt, "level": z_level}
            if meta.get("zone_type") == "crowd" and z_level in ("High", "Critical"):
                last_z = self._last_alert_ts.get(zid, -1e9)
                if timestamp - last_z >= self.alert_cooldown_seconds:
                    self._last_alert_ts[zid] = timestamp
                    alerts.append(
                        CrowdAlertEvent(
                            level=z_level,
                            person_count=cnt,
                            zone_id=zid,
                            zone_name=z_name,
                            timestamp=timestamp,
                        )
                    )

        return alerts

    def summary(self) -> dict[str, Any]:
        return {
            "current_person_count": self.current_count,
            "density_level": self.current_level,
            "peak_person_count": self.peak_count,
            "peak_timestamp": self.peak_ts,
            "thresholds": {
                "low_max": self.low_max,
                "medium_max": self.medium_max,
                "high_max": self.high_max,
            },
            "zones": self.zone_levels,
            "history": list(self.history),
            "note": CROWD_LIMITATION_NOTE,
        }

    def reset(self) -> None:
        self.history.clear()
        self.peak_count = 0
        self.peak_ts = None
        self.current_count = 0
        self.current_level = "Low"
        self.zone_levels.clear()
        self._last_alert_ts.clear()
        self._last_sample_ts = -1.0
