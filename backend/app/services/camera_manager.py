"""Backend camera worker manager, MJPEG live streaming, and batched DB persistence."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import cv2
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.database import session as db_session
from backend.app.models.entities import (
    Alert,
    AnalyticsRecord,
    Camera,
    CameraCalibrationRecord,
    DetectionRecord,
    TrackingHistory,
    VideoSession,
    Zone,
)
from backend.app.services.detector_registry import detector_registry
from backend.app.websocket.manager import ws_manager
from computer_vision.analytics.engine import AnalyticsEngine
from computer_vision.calibration.calibrator import CameraCalibration
from computer_vision.detection.preprocessing import preprocess_frame
from computer_vision.detection.visualization import (
    blend_heatmap,
    draw_hud,
    draw_tracks,
    draw_zones_and_lines,
)
from computer_vision.tracking.track_manager import TrackManager
from computer_vision.tracking.tracker import BaseTracker, create_tracker
from computer_vision.video.camera_source import CameraSourceError, VideoSource, create_video_source

logger = logging.getLogger(__name__)


def _zone_to_dict(z: Zone) -> dict[str, Any]:
    return {
        "id": z.id,
        "camera_id": z.camera_id,
        "zone_name": z.zone_name,
        "polygon_coordinates": z.polygon_coordinates,
        "coord_space": z.coord_space,
        "zone_type": z.zone_type,
        "config": z.config_json or {},
    }


def _cal_record_to_obj(rec: CameraCalibrationRecord | None) -> CameraCalibration:
    if rec is None:
        return CameraCalibration()
    return CameraCalibration.from_dict(
        {
            "mode": rec.mode,
            "reference_points": rec.reference_points_json,
            "distance_meters": rec.distance_meters,
            "world_points": rec.world_points_json,
            "homography_matrix": rec.homography_json,
            "speed_limit_kmh": rec.speed_limit_kmh,
            "notes": rec.notes,
        }
    )


@dataclass
class CameraRuntimeState:
    camera_id: int
    session_id: int
    stop_event: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)
    config: dict[str, Any] = field(default_factory=dict)
    latest_jpeg: bytes | None = None
    latest_frame_seq: int = 0
    runtime_fps: float = 0.0
    inference_ms: float = 0.0
    active_tracks: int = 0
    error_message: str | None = None
    tracker_name: str = "bytetrack"
    tracker: BaseTracker | None = None
    track_manager: TrackManager | None = None
    analytics: AnalyticsEngine | None = None
    last_snapshot: dict[str, Any] = field(default_factory=dict)


class CameraManager:
    """Manages active live camera worker threads with bounded JPEG buffers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._workers: dict[int, CameraRuntimeState] = {}

    def get_runtime(self, camera_id: int) -> CameraRuntimeState | None:
        with self._lock:
            return self._workers.get(camera_id)

    def start_camera(self, camera_id: int) -> None:
        with self._lock:
            existing = self._workers.get(camera_id)
            if existing and existing.thread and existing.thread.is_alive():
                return

        db = db_session.SessionLocal()
        try:
            cam = db.get(Camera, camera_id)
            if cam is None:
                raise LookupError(f"Camera {camera_id} not found.")
            zones = [_zone_to_dict(z) for z in db.scalars(select(Zone).where((Zone.camera_id == camera_id) | (Zone.camera_id.is_(None)))).all()]
            cal_obj = _cal_record_to_obj(cam.calibration)
            s = get_settings()
            cfg = dict(cam.config_json or {})
            cfg.setdefault("confidence", s.confidence_threshold)
            cfg.setdefault("imgsz", s.image_size)
            cfg.setdefault("tracker", s.default_tracker)
            cfg.setdefault("frame_skip", s.frame_skip)
            cfg.setdefault("class_filter", [])
            cfg.setdefault("blur_faces", s.privacy_blur_faces)
            cfg.setdefault("show_trajectories", True)
            cfg.setdefault("show_heatmap", False)

            session = VideoSession(
                camera_id=cam.id,
                source_type="live",
                original_filename=cam.name,
                status="running",
            )
            db.add(session)
            cam.status = "running"
            db.commit()
            db.refresh(session)

            src_info = (cam.camera_type, cam.source, cam.width, cam.height, cam.fps, cam.name)
            session_id = session.id
        finally:
            db.close()

        # Pre-check detector load cleanly before spawning loop
        detector = detector_registry.get_detector(auto_load=True)
        if not detector.loaded:
            self._mark_camera_error(camera_id, session_id, detector.load_error or "Model failed to load.")
            raise RuntimeError(detector.load_error or "Model failed to load.")

        s = get_settings()
        state = CameraRuntimeState(
            camera_id=camera_id,
            session_id=session_id,
            config=cfg,
            tracker_name=str(cfg.get("tracker", "bytetrack")).lower(),
            tracker=create_tracker(
                str(cfg.get("tracker", "bytetrack")),
                fps=float(src_info[4] or 25.0),
                confidence=float(cfg.get("confidence", 0.25)),
            ),
            track_manager=TrackManager(
                max_history=s.max_trajectory_points,
                stationary_epsilon_px=s.stationary_epsilon_px,
                stationary_seconds=s.stationary_seconds,
            ),
            analytics=AnalyticsEngine(
                zones=zones,
                calibration=cal_obj,
                crowd_thresholds=(s.crowd_low_max, s.crowd_medium_max, s.crowd_high_max),
            ),
        )
        t = threading.Thread(target=self._run_loop, args=(state, src_info), daemon=True, name=f"cam-{camera_id}")
        state.thread = t
        with self._lock:
            self._workers[camera_id] = state
        t.start()

    def stop_camera(self, camera_id: int) -> None:
        with self._lock:
            state = self._workers.get(camera_id)
        if state is not None:
            state.stop_event.set()
            if state.thread and state.thread.is_alive():
                state.thread.join(timeout=5.0)
            with self._lock:
                self._workers.pop(camera_id, None)

        db = db_session.SessionLocal()
        try:
            cam = db.get(Camera, camera_id)
            if cam:
                cam.status = "stopped"
                db.commit()
        finally:
            db.close()

    def stop_all(self) -> None:
        with self._lock:
            ids = list(self._workers.keys())
        for cid in ids:
            self.stop_camera(cid)

    def update_config(self, camera_id: int, config: dict[str, Any]) -> None:
        state = self.get_runtime(camera_id)
        if state is None:
            return
        with state.lock:
            new_tracker = str(config.get("tracker", state.tracker_name)).lower()
            new_conf = float(config.get("confidence", 0.25))
            state.config = dict(config)
            if new_tracker != state.tracker_name:
                state.tracker_name = new_tracker
                state.tracker = create_tracker(new_tracker, fps=25.0, confidence=new_conf)
            elif state.tracker is not None:
                state.tracker.update_thresholds(new_conf)

    def reload_zones(self, camera_id: int | None = None) -> None:
        with self._lock:
            targets = [self._workers[camera_id]] if (camera_id is not None and camera_id in self._workers) else list(self._workers.values())
        if not targets:
            return
        db = db_session.SessionLocal()
        try:
            for st in targets:
                zones = [_zone_to_dict(z) for z in db.scalars(select(Zone).where((Zone.camera_id == st.camera_id) | (Zone.camera_id.is_(None)))).all()]
                with st.lock:
                    if st.analytics:
                        st.analytics.set_zones(zones)
        finally:
            db.close()

    def reload_calibration(self, camera_id: int) -> None:
        st = self.get_runtime(camera_id)
        if st is None:
            return
        db = db_session.SessionLocal()
        try:
            rec = db.scalar(select(CameraCalibrationRecord).where(CameraCalibrationRecord.camera_id == camera_id))
            cal = _cal_record_to_obj(rec)
            with st.lock:
                if st.analytics:
                    st.analytics.set_calibration(cal)
        finally:
            db.close()

    def reset_counters(self, camera_id: int) -> None:
        st = self.get_runtime(camera_id)
        if st is None:
            return
        with st.lock:
            if st.analytics:
                st.analytics.reset_counters()
            if st.track_manager:
                st.track_manager.reset()
            if st.tracker:
                st.tracker.reset()

    def get_tracks(self, camera_id: int) -> list[dict[str, Any]]:
        st = self.get_runtime(camera_id)
        if st is None or st.track_manager is None:
            return []
        with st.lock:
            active = st.track_manager.list_active(include_history=True)
            archived = [t.to_dict(include_history=True) for t in list(st.track_manager.archived_tracks.values())[-50:]]
            return active + archived

    def get_heatmap_png(self, camera_id: int, kind: str = "movement") -> bytes | None:
        st = self.get_runtime(camera_id)
        if st is None or st.analytics is None:
            return None
        with st.lock:
            hm = st.analytics.crowd_heatmap if kind == "crowd" else st.analytics.heatmap
            return hm.encode_png((640, 360))

    def get_crowd_live_snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            workers = list(self._workers.values())
        items: list[dict[str, Any]] = []
        for st in workers:
            with st.lock:
                if st.last_snapshot:
                    items.append({"camera_id": st.camera_id, **st.last_snapshot})
        return items

    def _mark_camera_error(self, camera_id: int, session_id: int, message: str) -> None:
        db = db_session.SessionLocal()
        try:
            cam = db.get(Camera, camera_id)
            if cam:
                cam.status = "error"
            sess = db.get(VideoSession, session_id)
            if sess:
                sess.status = "failed"
                sess.error_message = message
                sess.end_time = datetime.now(UTC)
            alert = Alert(
                alert_type="camera_disconnect",
                severity="high",
                description=f"Camera #{camera_id}: {message}",
                camera_id=camera_id,
                session_id=session_id,
                status="unread",
            )
            db.add(alert)
            db.commit()
            db.refresh(alert)
            ws_manager.publish_threadsafe(
                "alerts",
                {
                    "type": "alert",
                    "alert": {
                        "id": alert.id,
                        "alert_type": alert.alert_type,
                        "severity": alert.severity,
                        "description": alert.description,
                        "camera_id": alert.camera_id,
                        "session_id": alert.session_id,
                        "tracking_id": alert.tracking_id,
                        "status": alert.status,
                        "created_at": alert.created_at.isoformat(),
                        "resolved_at": None,
                    },
                },
            )
        finally:
            db.close()

    def _run_loop(self, state: CameraRuntimeState, src_info: tuple[Any, ...]) -> None:
        ctype, raw_src, w, h, target_fps, cam_name = src_info
        source: VideoSource | None = None
        frame_idx = 0
        fps_window: deque[float] = deque(maxlen=20)
        infer_window: deque[float] = deque(maxlen=20)
        last_flush = time.monotonic()
        last_ws = 0.0
        last_tracks: list[Any] = []
        last_snap = None
        last_infer_ms = 0.0
        consecutive_failures = 0

        try:
            source = create_video_source(ctype, raw_src, width=w, height=h, fps=target_fps)
            source.open()
            detector = detector_registry.ensure_loaded()

            while not state.stop_event.is_set():
                t0 = time.perf_counter()
                ok, frame = source.read()
                if not ok or frame is None:
                    consecutive_failures += 1
                    if consecutive_failures >= 15:
                        raise CameraSourceError(f"Lost video signal from '{cam_name}'.")
                    time.sleep(0.05)
                    continue
                consecutive_failures = 0
                frame_idx += 1

                with state.lock:
                    cfg = dict(state.config)
                    tracker = state.tracker
                    track_mgr = state.track_manager
                    analytics = state.analytics
                    tname = state.tracker_name

                frame_skip = max(1, int(cfg.get("frame_skip", 1)))
                frame = preprocess_frame(
                    frame,
                    max_width=int(w or 640),
                    max_height=int(h or 360),
                    apply_face_blur=bool(cfg.get("blur_faces", False)),
                )

                now_wall = time.time()
                if frame_idx % frame_skip == 1 or frame_skip == 1 or last_snap is None:
                    class_filter = cfg.get("class_filter") or None
                    det_res = detector.predict(
                        frame,
                        confidence=float(cfg.get("confidence", 0.35)),
                        imgsz=int(cfg.get("imgsz", 640)),
                        class_filter=class_filter,
                    )
                    last_infer_ms = det_res.inference_ms
                    infer_window.append(last_infer_ms)

                    observations = tracker.update(det_res, frame) if tracker else []
                    visible, _ = track_mgr.update(observations, now_wall) if track_mgr else ([], [])
                    last_tracks = visible
                    if analytics:
                        last_snap = analytics.update(visible, frame.shape[:2], now_wall)
                        if last_snap.alert_candidates:
                            self._persist_alerts(state.camera_id, state.session_id, last_snap.alert_candidates)

                # Annotate frame for live MJPEG stream
                if analytics:
                    draw_zones_and_lines(
                        frame,
                        analytics.zones,
                        intruded_zone_ids=last_snap.intruded_zone_ids if last_snap else set(),
                    )
                    if cfg.get("show_heatmap"):
                        hm_bgr = analytics.heatmap.render_bgr((frame.shape[1], frame.shape[0]))
                        frame = blend_heatmap(frame, hm_bgr)
                draw_tracks(frame, last_tracks, show_trajectories=bool(cfg.get("show_trajectories", True)))

                elapsed = max(1e-4, time.perf_counter() - t0)
                fps_window.append(1.0 / elapsed)
                cur_fps = float(np.mean(fps_window)) if fps_window else 0.0
                avg_ms = float(np.mean(infer_window)) if infer_window else last_infer_ms

                draw_hud(
                    frame,
                    fps=cur_fps,
                    inference_ms=avg_ms,
                    active_tracks=len(last_tracks),
                    crowd_level=last_snap.crowd["density_level"] if last_snap else None,
                    tracker_name=tname,
                )

                ok_jpg, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                with state.lock:
                    if ok_jpg:
                        state.latest_jpeg = buf.tobytes()
                        state.latest_frame_seq += 1
                    state.runtime_fps = cur_fps
                    state.inference_ms = avg_ms
                    state.active_tracks = len(last_tracks)
                    if last_snap:
                        state.last_snapshot = {
                            "fps": round(cur_fps, 2),
                            "inference_ms": round(avg_ms, 2),
                            "active_tracks": len(last_tracks),
                            "counts": last_snap.counts,
                            "crowd": last_snap.crowd,
                            "speed_status": last_snap.speed_status,
                            "is_calibrated": last_snap.is_calibrated,
                        }

                now_mono = time.monotonic()
                if now_mono - last_ws >= 0.25 and last_snap:
                    last_ws = now_mono
                    ws_manager.publish_threadsafe(
                        f"live:{state.camera_id}",
                        {
                            "type": "telemetry",
                            "camera_id": state.camera_id,
                            "session_id": state.session_id,
                            "fps": round(cur_fps, 2),
                            "inference_ms": round(avg_ms, 2),
                            "active_tracks": len(last_tracks),
                            "counts": last_snap.counts,
                            "crowd": last_snap.crowd,
                            "speed_status": last_snap.speed_status,
                            "is_calibrated": last_snap.is_calibrated,
                        },
                    )

                if now_mono - last_flush >= 5.0 and last_snap:
                    last_flush = now_mono
                    self._flush_snapshot_db(state.session_id, cur_fps, avg_ms, frame_idx, last_tracks, last_snap)

        except Exception as exc:
            logger.exception("Camera worker #%s failed", state.camera_id)
            state.error_message = str(exc)
            self._mark_camera_error(state.camera_id, state.session_id, str(exc))
        finally:
            if source is not None:
                source.release()
            self._close_session(state.session_id, state.runtime_fps, state.inference_ms, frame_idx)
            with self._lock:
                self._workers.pop(state.camera_id, None)

    def _persist_alerts(self, camera_id: int, session_id: int, candidates: list[Any]) -> None:
        db = db_session.SessionLocal()
        try:
            for c in candidates:
                al = Alert(
                    alert_type=c.alert_type,
                    severity=c.severity,
                    description=c.description,
                    camera_id=camera_id,
                    session_id=session_id,
                    tracking_id=c.tracking_id,
                    status="unread",
                )
                db.add(al)
                db.flush()
                ws_manager.publish_threadsafe(
                    "alerts",
                    {
                        "type": "alert",
                        "alert": {
                            "id": al.id,
                            "alert_type": al.alert_type,
                            "severity": al.severity,
                            "description": al.description,
                            "camera_id": al.camera_id,
                            "session_id": al.session_id,
                            "tracking_id": al.tracking_id,
                            "status": al.status,
                            "created_at": al.created_at.isoformat() if al.created_at else datetime.now(UTC).isoformat(),
                            "resolved_at": None,
                        },
                    },
                )
            db.commit()
        finally:
            db.close()

    def _flush_snapshot_db(
        self,
        session_id: int,
        fps: float,
        infer_ms: float,
        frames: int,
        tracks: list[Any],
        snap: Any,
    ) -> None:
        db: Session = db_session.SessionLocal()
        try:
            sess = db.get(VideoSession, session_id)
            if sess:
                sess.processed_frames = frames
                sess.fps_measured = round(fps, 2)
                sess.avg_inference_ms = round(infer_ms, 2)
                sess.summary_json = {"counts": snap.counts, "crowd": {"density_level": snap.crowd["density_level"], "current_person_count": snap.crowd["current_person_count"]}}

            now = datetime.now(UTC)
            by_cls = snap.counts.get("by_class", {})
            ent = snap.counts.get("entry_by_class", {})
            ext = snap.counts.get("exit_by_class", {})
            all_cls = set(by_cls) | set(ent) | set(ext)
            for cname in all_cls:
                db.add(
                    AnalyticsRecord(
                        session_id=session_id,
                        object_class=cname,
                        total_count=int(by_cls.get(cname, 0)),
                        entry_count=int(ent.get(cname, 0)),
                        exit_count=int(ext.get(cname, 0)),
                        crowd_level=snap.crowd["density_level"] if cname == "person" else None,
                        timestamp=now,
                    )
                )
            for tr in tracks[:25]:
                db.add(
                    DetectionRecord(
                        session_id=session_id,
                        tracking_id=tr.track_id,
                        object_class=tr.class_name,
                        confidence=round(tr.confidence, 4),
                        bounding_box=[round(v, 1) for v in tr.bbox],
                        timestamp=now,
                    )
                )
                cx, cy = tr.center
                db.add(
                    TrackingHistory(
                        tracking_id=tr.track_id,
                        session_id=session_id,
                        object_class=tr.class_name,
                        position_x=round(cx, 1),
                        position_y=round(cy, 1),
                        speed_kmh=round(tr.speed_kmh, 1) if tr.speed_kmh is not None else None,
                        direction=tr.direction,
                        timestamp=now,
                    )
                )
            db.commit()
        finally:
            db.close()

    def _close_session(self, session_id: int, fps: float, infer_ms: float, frames: int) -> None:
        db = db_session.SessionLocal()
        try:
            sess = db.get(VideoSession, session_id)
            if sess and sess.status == "running":
                sess.status = "stopped"
                sess.end_time = datetime.now(UTC)
                sess.processed_frames = frames
                sess.fps_measured = round(fps, 2)
                sess.avg_inference_ms = round(infer_ms, 2)
                db.commit()
        finally:
            db.close()


camera_manager = CameraManager()
