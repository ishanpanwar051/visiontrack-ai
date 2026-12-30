"""Asynchronous uploaded video analysis service with ffmpeg H.264 remuxing."""

from __future__ import annotations

import logging
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np
from sqlalchemy import select

from backend.app.core.config import get_settings
from backend.app.database import session as db_session
from backend.app.models.entities import (
    Alert,
    AnalyticsRecord,
    DetectionRecord,
    TrackingHistory,
    VideoSession,
    Zone,
)
from backend.app.services.detector_registry import detector_registry
from computer_vision.analytics.engine import AnalyticsEngine
from computer_vision.detection.preprocessing import preprocess_frame
from computer_vision.detection.visualization import draw_hud, draw_tracks, draw_zones_and_lines
from computer_vision.tracking.track_manager import TrackManager
from computer_vision.tracking.tracker import create_tracker

logger = logging.getLogger(__name__)


def _transcode_to_h264(raw_mp4: Path, final_mp4: Path) -> Path:
    """Transcode OpenCV mp4v output to browser-playable H.264 MP4 when ffmpeg is available."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return raw_mp4
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(raw_mp4),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(final_mp4),
    ]
    res = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if res.returncode == 0 and final_mp4.is_file() and final_mp4.stat().st_size > 0:
        raw_mp4.unlink(missing_ok=True)
        return final_mp4
    logger.warning("ffmpeg H.264 transcode failed (%s); falling back to mp4v.", res.stderr[:300])
    return raw_mp4


class VideoJobService:
    """Single-worker executor to bound RAM/VRAM usage during large video uploads."""

    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="video-job")

    def enqueue(
        self,
        session_id: int,
        *,
        tracker_name: str = "bytetrack",
        confidence: float = 0.25,
        imgsz: int = 960,
        frame_skip: int = 1,
        blur_faces: bool = False,
    ) -> None:
        self._executor.submit(
            self._process_video,
            session_id,
            tracker_name,
            confidence,
            int(max(320, min(1280, imgsz))),
            max(1, frame_skip),
            blur_faces,
        )

    def _process_video(
        self,
        session_id: int,
        tracker_name: str,
        confidence: float,
        imgsz: int,
        frame_skip: int,
        blur_faces: bool,
    ) -> None:
        db = db_session.SessionLocal()
        cap: cv2.VideoCapture | None = None
        writer: cv2.VideoWriter | None = None
        try:
            sess = db.get(VideoSession, session_id)
            if sess is None or not sess.file_path:
                return
            input_path = Path(sess.file_path)
            if not input_path.is_file():
                raise FileNotFoundError("Uploaded video file missing from storage.")

            cap = cv2.VideoCapture(str(input_path))
            if not cap.isOpened():
                raise ValueError("OpenCV failed to decode the uploaded video file.")

            total_frames = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
            src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
            if not (1.0 <= src_fps <= 240.0):
                src_fps = 25.0
            src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640)
            src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 360)
            out_w = min(src_w, 960)
            scale = out_w / float(max(1, src_w))
            out_w = max(2, int(round(src_w * scale)) & ~1)
            out_h = max(2, int(round(src_h * scale)) & ~1)

            s = get_settings()
            zones = [
                {
                    "id": z.id,
                    "camera_id": z.camera_id,
                    "zone_name": z.zone_name,
                    "polygon_coordinates": z.polygon_coordinates,
                    "coord_space": z.coord_space,
                    "zone_type": z.zone_type,
                    "config": z.config_json or {},
                }
                for z in db.scalars(select(Zone).where(Zone.camera_id.is_(None))).all()
            ]

            sess.status = "processing"
            sess.total_frames = total_frames
            db.commit()

            detector = detector_registry.ensure_loaded()
            tracker = create_tracker(tracker_name, fps=src_fps, confidence=confidence)
            track_mgr = TrackManager(
                max_history=s.max_trajectory_points,
                stationary_epsilon_px=s.stationary_epsilon_px,
                stationary_seconds=s.stationary_seconds,
            )
            analytics = AnalyticsEngine(
                zones=zones,
                crowd_thresholds=(s.crowd_low_max, s.crowd_medium_max, s.crowd_high_max),
            )

            raw_out = s.outputs_dir / f"session_{session_id}_raw.mp4"
            final_out = s.outputs_dir / f"session_{session_id}.mp4"
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            writer = cv2.VideoWriter(str(raw_out), fourcc, src_fps / frame_skip if frame_skip > 1 else src_fps, (out_w, out_h))

            processed = 0
            written = 0
            infer_times: list[float] = []
            last_snap = None
            t_start = time.perf_counter()
            last_progress_save = 0.0
            det_rows: list[DetectionRecord] = []
            hist_rows: list[TrackingHistory] = []
            alerts_to_save: list[Alert] = []
            base_ts = datetime.now(UTC)

            while True:
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                processed += 1
                if frame_skip > 1 and (processed - 1) % frame_skip != 0:
                    continue

                frame = preprocess_frame(frame, max_width=out_w, max_height=out_h, apply_face_blur=blur_faces)
                if frame.shape[1] != out_w or frame.shape[0] != out_h:
                    frame = cv2.resize(frame, (out_w, out_h))

                vid_ts = processed / src_fps
                det_res = detector.predict(frame, confidence=confidence, imgsz=imgsz)
                infer_times.append(det_res.inference_ms)
                obs = tracker.update(det_res, frame)
                visible, _ = track_mgr.update(obs, vid_ts)
                last_snap = analytics.update(visible, frame.shape[:2], vid_ts)

                for c in last_snap.alert_candidates:
                    alerts_to_save.append(
                        Alert(
                            alert_type=c.alert_type,
                            severity=c.severity,
                            description=c.description,
                            session_id=session_id,
                            tracking_id=c.tracking_id,
                            status="unread",
                        )
                    )

                # Sample detections & tracking history every ~15 processed frames to avoid DB bloat
                if written % 15 == 0:
                    for tr in visible:
                        det_rows.append(
                            DetectionRecord(
                                session_id=session_id,
                                tracking_id=tr.track_id,
                                object_class=tr.class_name,
                                confidence=round(tr.confidence, 4),
                                bounding_box=[round(v, 1) for v in tr.bbox],
                                timestamp=base_ts,
                            )
                        )
                        cx, cy = tr.center
                        hist_rows.append(
                            TrackingHistory(
                                tracking_id=tr.track_id,
                                session_id=session_id,
                                object_class=tr.class_name,
                                position_x=round(cx, 1),
                                position_y=round(cy, 1),
                                speed_kmh=round(tr.speed_kmh, 1) if tr.speed_kmh is not None else None,
                                direction=tr.direction,
                                timestamp=base_ts,
                            )
                        )

                draw_zones_and_lines(frame, zones, intruded_zone_ids=last_snap.intruded_zone_ids)
                draw_tracks(frame, visible, show_trajectories=True)
                elapsed = max(1e-4, time.perf_counter() - t_start)
                cur_fps = (written + 1) / elapsed
                draw_hud(
                    frame,
                    fps=cur_fps,
                    inference_ms=det_res.inference_ms,
                    active_tracks=len(visible),
                    crowd_level=last_snap.crowd["density_level"],
                    tracker_name=tracker_name,
                )
                writer.write(frame)
                written += 1

                now_mono = time.monotonic()
                if now_mono - last_progress_save >= 0.8:
                    last_progress_save = now_mono
                    sess.processed_frames = processed
                    sess.progress_pct = round((processed / total_frames) * 100.0, 1) if total_frames > 0 else 50.0
                    db.commit()

            writer.release()
            writer = None
            cap.release()
            cap = None

            out_path = _transcode_to_h264(raw_out, final_out)
            total_elapsed = max(1e-4, time.perf_counter() - t_start)
            measured_fps = written / total_elapsed
            avg_ms = float(np.mean(infer_times)) if infer_times else 0.0

            counts = analytics.counter.summary()
            crowd_sum = analytics.crowd_analyzer.summary()
            all_tracks = [t.to_dict(include_history=True) for t in list(track_mgr.active_tracks.values()) + list(track_mgr.archived_tracks.values())]

            # Save records
            if det_rows:
                db.bulk_save_objects(det_rows[:2000])
            if hist_rows:
                db.bulk_save_objects(hist_rows[:3000])
            for al in alerts_to_save:
                db.add(al)

            by_cls = counts.get("by_class", {})
            ent = counts.get("entry_by_class", {})
            ext = counts.get("exit_by_class", {})
            for cname in set(by_cls) | set(ent) | set(ext):
                db.add(
                    AnalyticsRecord(
                        session_id=session_id,
                        object_class=cname,
                        total_count=int(by_cls.get(cname, 0)),
                        entry_count=int(ent.get(cname, 0)),
                        exit_count=int(ext.get(cname, 0)),
                        crowd_level=crowd_sum["density_level"] if cname == "person" else None,
                    )
                )

            sess.annotated_path = str(out_path)
            sess.status = "completed"
            sess.progress_pct = 100.0
            sess.processed_frames = processed
            sess.total_frames = max(total_frames, processed)
            sess.fps_measured = round(measured_fps, 2)
            sess.avg_inference_ms = round(avg_ms, 2)
            sess.end_time = datetime.now(UTC)
            sess.summary_json = {
                "counts": counts,
                "crowd": {
                    "density_level": crowd_sum["density_level"],
                    "peak_person_count": crowd_sum["peak_person_count"],
                },
                "tracker": tracker_name,
                "frames_written": written,
                "total_tracks": len(all_tracks),
                "tracks_preview": all_tracks[:150],
            }
            db.commit()
        except Exception as exc:
            logger.exception("Video job %s failed", session_id)
            db.rollback()
            sess = db.get(VideoSession, session_id)
            if sess:
                sess.status = "failed"
                sess.error_message = str(exc)
                sess.end_time = datetime.now(UTC)
                db.add(
                    Alert(
                        alert_type="processing_error",
                        severity="high",
                        description=f"Video session #{session_id} failed: {exc}",
                        session_id=session_id,
                        status="unread",
                    )
                )
                db.commit()
        finally:
            if cap is not None:
                cap.release()
            if writer is not None:
                writer.release()
            db.close()


video_job_service = VideoJobService()
