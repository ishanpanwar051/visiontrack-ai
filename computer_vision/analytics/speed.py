"""Approximate calibrated vehicle speed estimation and overspeed event generation."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from computer_vision.calibration.calibrator import (
    CALIBRATION_LIMITATION_NOTE,
    UNCALIBRATED_MESSAGE,
    CameraCalibration,
)
from computer_vision.detection.constants import VEHICLE_CLASSES
from computer_vision.tracking.trajectory import TrackState


@dataclass(slots=True)
class OverspeedEvent:
    track_id: int
    class_name: str
    speed_kmh: float
    speed_limit_kmh: float
    timestamp: float


class SpeedEstimator:
    """Estimates approximate vehicle speed in km/h only when camera calibration is configured."""

    def __init__(
        self,
        calibration: CameraCalibration | None = None,
        *,
        min_dt_seconds: float = 0.25,
        max_plausible_kmh: float = 220.0,
        ema_alpha: float = 0.35,
    ) -> None:
        self.calibration = calibration or CameraCalibration()
        self.min_dt_seconds = min_dt_seconds
        self.max_plausible_kmh = max_plausible_kmh
        self.ema_alpha = ema_alpha
        self._alerted_ids: set[int] = set()

    def set_calibration(self, calibration: CameraCalibration) -> None:
        self.calibration = calibration
        self._alerted_ids.clear()

    @property
    def status_message(self) -> str:
        return CALIBRATION_LIMITATION_NOTE if self.calibration.is_calibrated else UNCALIBRATED_MESSAGE

    def update(
        self,
        tracks: Sequence[TrackState],
        frame_shape: tuple[int, int],
        timestamp: float,
    ) -> list[OverspeedEvent]:
        if not self.calibration.is_calibrated:
            for tr in tracks:
                tr.speed_kmh = None
            return []

        events: list[OverspeedEvent] = []
        limit = self.calibration.speed_limit_kmh

        for tr in tracks:
            if tr.class_name not in VEHICLE_CLASSES or len(tr.history) < 2:
                tr.speed_kmh = None
                continue

            curr_x, curr_y, curr_t = tr.history[-1]
            ref_pt = None
            ref_t = curr_t
            for hx, hy, ht in reversed(list(tr.history)[:-1]):
                if curr_t - ht >= self.min_dt_seconds:
                    ref_pt = (hx, hy)
                    ref_t = ht
                    break
            if ref_pt is None:
                continue

            dt = curr_t - ref_t
            if dt <= 1e-4:
                continue
            dist_m = self.calibration.distance_in_meters(ref_pt, (curr_x, curr_y), frame_size=frame_shape)
            if dist_m is None:
                continue

            speed_kmh = (dist_m / dt) * 3.6
            if speed_kmh < 0.0 or speed_kmh > self.max_plausible_kmh:
                continue  # Suppress impossible tracking-jump spikes

            if tr.speed_kmh is None:
                tr.speed_kmh = speed_kmh
            else:
                tr.speed_kmh = self.ema_alpha * speed_kmh + (1.0 - self.ema_alpha) * tr.speed_kmh

            if tr.speed_kmh > limit and tr.track_id not in self._alerted_ids:
                self._alerted_ids.add(tr.track_id)
                events.append(
                    OverspeedEvent(
                        track_id=tr.track_id,
                        class_name=tr.class_name,
                        speed_kmh=round(tr.speed_kmh, 1),
                        speed_limit_kmh=limit,
                        timestamp=timestamp,
                    )
                )

        return events

    def reset(self) -> None:
        self._alerted_ids.clear()
