"""Orchestrator combining counting, movement heatmaps, speed, zones, and crowd analytics."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from computer_vision.calibration.calibrator import CameraCalibration
from computer_vision.tracking.trajectory import TrackState

from .counting import LineCrossingCounter
from .crowd import CrowdAnalyzer
from .movement import HeatmapAccumulator
from .speed import SpeedEstimator
from .zones import ZoneMonitor


@dataclass(slots=True)
class AlertCandidate:
    alert_type: str
    severity: str
    description: str
    tracking_id: int | None
    timestamp: float


@dataclass(slots=True)
class FrameAnalyticsSnapshot:
    counts: dict[str, Any]
    crowd: dict[str, Any]
    speed_status: str
    is_calibrated: bool
    intruded_zone_ids: set[int]
    alert_candidates: list[AlertCandidate] = field(default_factory=list)


class AnalyticsEngine:
    """Self-contained per-camera or per-video analytics state."""

    def __init__(
        self,
        *,
        zones: Sequence[dict[str, Any]] | None = None,
        calibration: CameraCalibration | None = None,
        crowd_thresholds: tuple[int, int, int] = (5, 15, 30),
    ) -> None:
        self.zones: list[dict[str, Any]] = list(zones or [])
        self.counter = LineCrossingCounter(self.zones)
        self.zone_monitor = ZoneMonitor(self.zones)
        self.speed_estimator = SpeedEstimator(calibration)
        self.crowd_analyzer = CrowdAnalyzer(
            low_max=crowd_thresholds[0],
            medium_max=crowd_thresholds[1],
            high_max=crowd_thresholds[2],
        )
        self.heatmap = HeatmapAccumulator()
        self.crowd_heatmap = HeatmapAccumulator()

    def set_zones(self, zones: Sequence[dict[str, Any]]) -> None:
        self.zones = list(zones)
        self.counter.set_lines(self.zones)
        self.zone_monitor.set_zones(self.zones)

    def set_calibration(self, calibration: CameraCalibration) -> None:
        self.speed_estimator.set_calibration(calibration)

    def update(
        self,
        tracks: Sequence[TrackState],
        frame_shape: tuple[int, int],
        timestamp: float,
    ) -> FrameAnalyticsSnapshot:
        self.heatmap.update(tracks, frame_shape)
        self.crowd_heatmap.update(tracks, frame_shape, class_filter="person")

        self.counter.update(tracks, frame_shape, timestamp)
        zone_events = self.zone_monitor.update(tracks, frame_shape, timestamp)
        speed_events = self.speed_estimator.update(tracks, frame_shape, timestamp)

        zone_meta = {int(z.get("id", 0)): z for z in self.zones}
        crowd_events = self.crowd_analyzer.update(
            tracks,
            self.zone_monitor.person_counts_by_zone,
            zone_meta,
            timestamp,
        )

        alerts: list[AlertCandidate] = []
        for ze in zone_events:
            if ze.event_type == "zone_entry":
                alerts.append(
                    AlertCandidate(
                        alert_type="zone_intrusion",
                        severity="high",
                        description=ze.details,
                        tracking_id=ze.track_id,
                        timestamp=ze.timestamp,
                    )
                )
            elif ze.event_type == "wrong_direction":
                alerts.append(
                    AlertCandidate(
                        alert_type="wrong_direction",
                        severity="high",
                        description=ze.details,
                        tracking_id=ze.track_id,
                        timestamp=ze.timestamp,
                    )
                )

        for se in speed_events:
            alerts.append(
                AlertCandidate(
                    alert_type="overspeed",
                    severity="high" if se.speed_kmh < se.speed_limit_kmh * 1.3 else "critical",
                    description=(
                        f"{se.class_name} (#{se.track_id}) estimated at {se.speed_kmh:.1f} km/h "
                        f"(limit {se.speed_limit_kmh:.0f} km/h)."
                    ),
                    tracking_id=se.track_id,
                    timestamp=se.timestamp,
                )
            )

        for ce in crowd_events:
            alerts.append(
                AlertCandidate(
                    alert_type="crowd_threshold",
                    severity="critical" if ce.level == "Critical" else "high",
                    description=(
                        f"Crowd density {ce.level} in {ce.zone_name}: "
                        f"{ce.person_count} people detected."
                    ),
                    tracking_id=None,
                    timestamp=ce.timestamp,
                )
            )

        return FrameAnalyticsSnapshot(
            counts=self.counter.summary(),
            crowd=self.crowd_analyzer.summary(),
            speed_status=self.speed_estimator.status_message,
            is_calibrated=self.speed_estimator.calibration.is_calibrated,
            intruded_zone_ids=set(self.zone_monitor.intruded_zone_ids),
            alert_candidates=alerts,
        )

    def reset_counters(self) -> None:
        self.counter.reset()
        self.zone_monitor.reset()
        self.speed_estimator.reset()
        self.crowd_analyzer.reset()
        self.heatmap.reset()
        self.crowd_heatmap.reset()
