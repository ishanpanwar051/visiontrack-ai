"""Reusable standalone FrameProcessor wiring preprocessing, detection, tracking, analytics, and rendering."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from computer_vision.analytics.engine import AnalyticsEngine, FrameAnalyticsSnapshot
from computer_vision.detection.detector import ObjectDetector
from computer_vision.detection.preprocessing import preprocess_frame
from computer_vision.detection.visualization import (
    blend_heatmap,
    draw_hud,
    draw_tracks,
    draw_zones_and_lines,
)
from computer_vision.tracking.track_manager import TrackManager
from computer_vision.tracking.tracker import BaseTracker


class FrameProcessor:
    """Processes video frames end-to-end without FastAPI or database coupling."""

    def __init__(
        self,
        detector: ObjectDetector,
        tracker: BaseTracker,
        track_manager: TrackManager,
        analytics: AnalyticsEngine,
        *,
        tracker_name: str = "bytetrack",
        max_width: int | None = 640,
        max_height: int | None = 360,
        blur_faces: bool = False,
        show_trajectories: bool = True,
        show_heatmap: bool = False,
    ) -> None:
        self.detector = detector
        self.tracker = tracker
        self.track_manager = track_manager
        self.analytics = analytics
        self.tracker_name = tracker_name
        self.max_width = max_width
        self.max_height = max_height
        self.blur_faces = blur_faces
        self.show_trajectories = show_trajectories
        self.show_heatmap = show_heatmap

    def process_frame(
        self,
        frame: np.ndarray,
        timestamp: float | None = None,
        *,
        annotate: bool = True,
    ) -> tuple[np.ndarray, FrameAnalyticsSnapshot, float, float]:
        t0 = time.perf_counter()
        ts = time.time() if timestamp is None else timestamp
        work = preprocess_frame(
            frame,
            max_width=self.max_width,
            max_height=self.max_height,
            apply_face_blur=self.blur_faces,
        )
        det_res = self.detector.predict(work)
        obs = self.tracker.update(det_res, work)
        visible, _ = self.track_manager.update(obs, ts)
        snap = self.analytics.update(visible, work.shape[:2], ts)

        elapsed = max(1e-4, time.perf_counter() - t0)
        fps = 1.0 / elapsed

        if annotate:
            draw_zones_and_lines(work, self.analytics.zones, intruded_zone_ids=snap.intruded_zone_ids)
            if self.show_heatmap:
                hm = self.analytics.heatmap.render_bgr((work.shape[1], work.shape[0]))
                work = blend_heatmap(work, hm)
            draw_tracks(work, visible, show_trajectories=self.show_trajectories)
            draw_hud(
                work,
                fps=fps,
                inference_ms=det_res.inference_ms,
                active_tracks=len(visible),
                crowd_level=snap.crowd["density_level"],
                tracker_name=self.tracker_name,
            )

        return work, snap, det_res.inference_ms, fps

    def serialize_tracks(self) -> list[dict[str, Any]]:
        return self.track_manager.list_active(include_history=True)
