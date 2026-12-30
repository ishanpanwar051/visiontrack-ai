"""Detections, tracking lookup, analytics, alerts, models, evaluation, reports, and settings APIs."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.database.session import get_db
from backend.app.models.entities import (
    Alert,
    AnalyticsRecord,
    AppSetting,
    Camera,
    CameraCalibrationRecord,
    DetectionRecord,
    TrackingHistory,
    VideoSession,
)
from backend.app.schemas.domain import (
    AlertResponse,
    AlertUpdate,
    AppSettingsUpdate,
    ModelConfigUpdate,
    ModelSwitchRequest,
)
from backend.app.services.camera_manager import camera_manager
from backend.app.services.detector_registry import detector_registry
from backend.app.services.report_service import (
    build_report_summary,
    render_report_csv,
    render_report_pdf,
)
from backend.app.services.retention_service import cleanup_expired_videos
from computer_vision.analytics.crowd import CROWD_LIMITATION_NOTE, classify_density
from computer_vision.calibration.calibrator import CameraCalibration
from computer_vision.detection.constants import VEHICLE_CLASSES
from computer_vision.evaluation.compare import save_report
from computer_vision.evaluation.detection_eval import benchmark_detector

router = APIRouter()


# --- Detections & Tracking ---
@router.get("/detections", tags=["detections"])
def list_detections(
    limit: int = Query(default=100, ge=1, le=500),
    object_class: str | None = None,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(DetectionRecord).order_by(DetectionRecord.id.desc()).limit(limit)
    if object_class:
        stmt = stmt.where(DetectionRecord.object_class == object_class.strip().lower())
    rows = db.scalars(stmt).all()
    return [
        {
            "id": r.id,
            "session_id": r.session_id,
            "tracking_id": r.tracking_id,
            "object_class": r.object_class,
            "confidence": r.confidence,
            "bounding_box": r.bounding_box,
            "timestamp": r.timestamp.isoformat(),
        }
        for r in rows
    ]


@router.get("/detections/{session_id}", tags=["detections"])
def list_session_detections(
    session_id: int,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    if db.get(VideoSession, session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    rows = db.scalars(
        select(DetectionRecord)
        .where(DetectionRecord.session_id == session_id)
        .order_by(DetectionRecord.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": r.id,
            "session_id": r.session_id,
            "tracking_id": r.tracking_id,
            "object_class": r.object_class,
            "confidence": r.confidence,
            "bounding_box": r.bounding_box,
            "timestamp": r.timestamp.isoformat(),
        }
        for r in rows
    ]


@router.get("/tracking/{session_id}/tracks", tags=["tracking"])
def get_session_tracks(
    session_id: int,
    track_id: str | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sess = db.get(VideoSession, session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    tracks = list((sess.summary_json or {}).get("tracks_preview") or [])
    if track_id:
        needle = track_id.strip()
        tracks = [t for t in tracks if needle in str(t.get("track_id", ""))]
    return {"session_id": session_id, "tracks": tracks}


@router.get("/tracking/{session_id}/tracks/{track_id}", tags=["tracking"])
def get_track_history(
    session_id: int,
    track_id: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.scalars(
        select(TrackingHistory)
        .where(TrackingHistory.session_id == session_id, TrackingHistory.tracking_id == track_id)
        .order_by(TrackingHistory.id.asc())
        .limit(500)
    ).all()
    return {
        "session_id": session_id,
        "track_id": track_id,
        "history": [
            {
                "x": r.position_x,
                "y": r.position_y,
                "speed_kmh": r.speed_kmh,
                "direction": r.direction,
                "timestamp": r.timestamp.isoformat(),
            }
            for r in rows
        ],
    }


# --- Analytics ---
def _latest_counts_by_class(db: Session) -> dict[str, dict[str, int]]:
    sub = (
        select(
            AnalyticsRecord.session_id,
            AnalyticsRecord.object_class,
            func.max(AnalyticsRecord.total_count).label("max_total"),
            func.max(AnalyticsRecord.entry_count).label("max_entry"),
            func.max(AnalyticsRecord.exit_count).label("max_exit"),
        )
        .group_by(AnalyticsRecord.session_id, AnalyticsRecord.object_class)
        .subquery()
    )
    rows = db.execute(
        select(
            sub.c.object_class,
            func.sum(sub.c.max_total),
            func.sum(sub.c.max_entry),
            func.sum(sub.c.max_exit),
        ).group_by(sub.c.object_class)
    ).all()
    return {
        cname: {"total": int(tot or 0), "entry": int(ent or 0), "exit": int(ext or 0)}
        for cname, tot, ent, ext in rows
    }


@router.get("/analytics/overview", tags=["analytics"])
def analytics_overview(db: Session = Depends(get_db)) -> dict[str, Any]:
    by_class = _latest_counts_by_class(db)
    total_objects = sum(v["total"] for v in by_class.values())
    total_people = by_class.get("person", {}).get("total", 0)
    total_vehicles = sum(v["total"] for k, v in by_class.items() if k in VEHICLE_CLASSES)

    cams = db.scalars(select(Camera)).all()
    active_cams = 0
    active_ids = 0
    fps_sum = 0.0
    for c in cams:
        rt = camera_manager.get_runtime(c.id)
        if rt and rt.thread and rt.thread.is_alive():
            active_cams += 1
            active_ids += rt.active_tracks
            fps_sum += rt.runtime_fps

    unread_alerts = int(db.scalar(select(func.count(Alert.id)).where(Alert.status == "unread")) or 0)

    obj_dist = [
        {"class_name": k, "count": v["total"]}
        for k, v in sorted(by_class.items(), key=lambda x: -x[1]["total"])
        if v["total"] > 0
    ]
    entry_vs_exit = [
        {"label": k, "entry": v["entry"], "exit": v["exit"]}
        for k, v in sorted(by_class.items())
        if v["entry"] > 0 or v["exit"] > 0
    ]

    # Hourly buckets from actual detections
    det_times = db.scalars(select(DetectionRecord.timestamp).order_by(DetectionRecord.id.desc()).limit(2000)).all()
    hourly: dict[str, int] = defaultdict(int)
    for dt in det_times:
        hourly[dt.strftime("%m-%d %H:00")] += 1
    hourly_activity = [{"hour": h, "count": c} for h, c in sorted(hourly.items())[-12:]]

    # Crowd timeline from persisted person snapshots
    crowd_rows = db.scalars(
        select(AnalyticsRecord)
        .where(AnalyticsRecord.object_class == "person", AnalyticsRecord.crowd_level.is_not(None))
        .order_by(AnalyticsRecord.id.desc())
        .limit(40)
    ).all()
    crowd_density = [
        {
            "timestamp": r.timestamp.strftime("%H:%M:%S"),
            "person_count": r.total_count,
            "level": r.crowd_level or "Low",
        }
        for r in reversed(crowd_rows)
    ]

    # Performance from completed/running sessions with real measured FPS
    perf_sessions = db.scalars(
        select(VideoSession)
        .where(VideoSession.fps_measured.is_not(None))
        .order_by(VideoSession.id.desc())
        .limit(8)
    ).all()
    performance = [
        {
            "label": (s.original_filename or f"#{s.id}")[:14],
            "fps": round(s.fps_measured or 0.0, 2),
            "inference_ms": round(s.avg_inference_ms or 0.0, 2),
        }
        for s in reversed(perf_sessions)
    ]

    return {
        "total_objects_detected": total_objects,
        "active_tracking_ids": active_ids,
        "total_people": total_people,
        "total_vehicles": total_vehicles,
        "current_fps": round(fps_sum, 2),
        "active_cameras": active_cams,
        "total_cameras": len(cams),
        "unread_alerts": unread_alerts,
        "object_distribution": obj_dist,
        "hourly_activity": hourly_activity,
        "entry_vs_exit": entry_vs_exit,
        "crowd_density": crowd_density,
        "performance": performance,
    }


@router.get("/analytics/objects", tags=["analytics"])
def analytics_objects(db: Session = Depends(get_db)) -> dict[str, Any]:
    by_class = _latest_counts_by_class(db)
    return {
        "by_class": [
            {"class_name": k, "total": v["total"], "entry": v["entry"], "exit": v["exit"]}
            for k, v in sorted(by_class.items())
        ]
    }


@router.get("/analytics/traffic", tags=["analytics"])
def analytics_traffic(db: Session = Depends(get_db)) -> dict[str, Any]:
    by_class = _latest_counts_by_class(db)
    vehicle_totals = {c: by_class.get(c, {}).get("total", 0) for c in sorted(VEHICLE_CLASSES)}
    entry_vs_exit = [
        {"class_name": c, "entry": by_class.get(c, {}).get("entry", 0), "exit": by_class.get(c, {}).get("exit", 0)}
        for c in sorted(VEHICLE_CLASSES)
        if by_class.get(c, {}).get("entry", 0) > 0 or by_class.get(c, {}).get("exit", 0) > 0
    ]
    overspeed = db.scalars(
        select(Alert).where(Alert.alert_type == "overspeed").order_by(Alert.id.desc()).limit(50)
    ).all()
    cams = db.scalars(select(Camera)).all()
    cal_summary = []
    for cam in cams:
        rec = db.scalar(select(CameraCalibrationRecord).where(CameraCalibrationRecord.camera_id == cam.id))
        cal = CameraCalibration.from_dict(
            None
            if rec is None
            else {
                "mode": rec.mode,
                "reference_points": rec.reference_points_json,
                "distance_meters": rec.distance_meters,
                "world_points": rec.world_points_json,
                "homography_matrix": rec.homography_json,
                "speed_limit_kmh": rec.speed_limit_kmh,
            }
        )
        d = cal.to_dict()
        cal_summary.append(
            {
                "camera_id": cam.id,
                "camera_name": cam.name,
                "is_calibrated": d["is_calibrated"],
                "mode": d["mode"],
                "speed_limit_kmh": d["speed_limit_kmh"],
                "message": d["message"],
            }
        )
    return {
        "vehicle_totals": vehicle_totals,
        "entry_vs_exit": entry_vs_exit,
        "overspeed_alerts": [
            {
                "id": a.id,
                "alert_type": a.alert_type,
                "severity": a.severity,
                "description": a.description,
                "camera_id": a.camera_id,
                "session_id": a.session_id,
                "tracking_id": a.tracking_id,
                "status": a.status,
                "created_at": a.created_at.isoformat(),
                "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
            }
            for a in overspeed
        ],
        "calibration_summary": cal_summary,
    }


def _read_effective_settings(db: Session) -> dict[str, Any]:
    s = get_settings()
    stored = {row.key: row.value_json for row in db.scalars(select(AppSetting)).all()}
    return {
        "default_tracker": stored.get("default_tracker", {}).get("value", s.default_tracker),
        "frame_skip": stored.get("frame_skip", {}).get("value", s.frame_skip),
        "privacy_blur_faces": stored.get("privacy_blur_faces", {}).get("value", s.privacy_blur_faces),
        "video_retention_days": stored.get("video_retention_days", {}).get("value", s.video_retention_days),
        "crowd_low_max": stored.get("crowd_low_max", {}).get("value", s.crowd_low_max),
        "crowd_medium_max": stored.get("crowd_medium_max", {}).get("value", s.crowd_medium_max),
        "crowd_high_max": stored.get("crowd_high_max", {}).get("value", s.crowd_high_max),
        "database_backend": "sqlite" if s.is_sqlite else "postgresql",
        "max_upload_mb": s.max_upload_mb,
    }


@router.get("/analytics/crowd", tags=["analytics"])
def analytics_crowd(db: Session = Depends(get_db)) -> dict[str, Any]:
    eff = _read_effective_settings(db)
    low_max = int(eff["crowd_low_max"])
    med_max = int(eff["crowd_medium_max"])
    high_max = int(eff["crowd_high_max"])

    live_snaps = camera_manager.get_crowd_live_snapshot()
    cur_count = sum(int(x.get("crowd", {}).get("current_person_count", 0)) for x in live_snaps)
    peak_count = max([int(x.get("crowd", {}).get("peak_person_count", 0)) for x in live_snaps], default=0)

    zones_out = []
    cam_names = {c.id: c.name for c in db.scalars(select(Camera)).all()}
    for snap in live_snaps:
        cid = snap["camera_id"]
        for zid, info in (snap.get("crowd", {}).get("zones") or {}).items():
            zones_out.append(
                {
                    "camera_id": cid,
                    "camera_name": cam_names.get(cid, f"Camera {cid}"),
                    "zone_id": int(zid),
                    "zone_name": info["zone_name"],
                    "person_count": int(info["person_count"]),
                    "level": info["level"],
                }
            )

    rows = db.scalars(
        select(AnalyticsRecord)
        .where(AnalyticsRecord.object_class == "person")
        .order_by(AnalyticsRecord.id.desc())
        .limit(60)
    ).all()
    if rows:
        peak_count = max(peak_count, max(r.total_count for r in rows))
    history = [
        {
            "timestamp": r.timestamp.strftime("%H:%M:%S"),
            "person_count": r.total_count,
            "level": r.crowd_level or classify_density(r.total_count, low_max=low_max, medium_max=med_max, high_max=high_max),
        }
        for r in reversed(rows)
    ]

    return {
        "current_person_count": cur_count,
        "density_level": classify_density(cur_count, low_max=low_max, medium_max=med_max, high_max=high_max),
        "peak_person_count": peak_count,
        "thresholds": {"low_max": low_max, "medium_max": med_max, "high_max": high_max},
        "zones": zones_out,
        "history": history,
        "note": CROWD_LIMITATION_NOTE,
    }


# --- Alerts ---
@router.get("/alerts", response_model=list[AlertResponse], tags=["alerts"])
def list_alerts(
    status: str | None = None,
    severity: str | None = None,
    alert_type: str | None = None,
    search: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[Alert]:
    stmt = select(Alert).order_by(Alert.id.desc()).limit(limit)
    if status:
        stmt = stmt.where(Alert.status == status)
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    if alert_type:
        stmt = stmt.where(Alert.alert_type == alert_type)
    if search:
        stmt = stmt.where(Alert.description.ilike(f"%{search.strip()}%"))
    return list(db.scalars(stmt).all())


@router.patch("/alerts/{alert_id}", response_model=AlertResponse, tags=["alerts"])
def update_alert(alert_id: int, payload: AlertUpdate, db: Session = Depends(get_db)) -> Alert:
    al = db.get(Alert, alert_id)
    if al is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    al.status = payload.status
    if payload.status == "resolved":
        al.resolved_at = datetime.now(UTC)
    db.commit()
    db.refresh(al)
    return al


@router.post("/alerts/mark-all-read", tags=["alerts"])
def mark_all_alerts_read(db: Session = Depends(get_db)) -> dict[str, int]:
    res = db.execute(update(Alert).where(Alert.status == "unread").values(status="read"))
    db.commit()
    return {"updated": int(res.rowcount or 0)}


# --- Models & Evaluation ---
@router.get("/models/current", tags=["models"])
def get_current_model() -> dict[str, Any]:
    return detector_registry.get_detector(auto_load=False).metadata()


@router.get("/models/available", tags=["models"])
def get_available_models() -> dict[str, Any]:
    return {"models": detector_registry.list_available()}


@router.post("/models/switch", tags=["models"])
def switch_model(payload: ModelSwitchRequest) -> dict[str, Any]:
    try:
        return detector_registry.switch_model(payload.weights_name, device=payload.device)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.patch("/models/config", tags=["models"])
def update_model_config(payload: ModelConfigUpdate) -> dict[str, Any]:
    det = detector_registry.get_detector(auto_load=False)
    det.update_config(
        confidence=payload.confidence_threshold,
        imgsz=payload.image_size,
        class_filter=payload.class_filter,
    )
    return det.metadata()


@router.get("/evaluation/reports", tags=["evaluation"])
def list_evaluation_reports() -> dict[str, Any]:
    rdir = Path(get_settings().reports_dir)
    reports = []
    if rdir.is_dir():
        for p in sorted(rdir.glob("*.json"), reverse=True)[:30]:
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                reports.append(
                    {
                        "filename": p.name,
                        "generated_at": data.get("generated_at", ""),
                        "title": data.get("title"),
                        "data": data,
                    }
                )
            except Exception:
                continue
    return {"reports": reports}


@router.post("/evaluation/benchmark", tags=["evaluation"])
def run_hardware_benchmark(frames: int = Query(default=15, ge=5, le=60)) -> dict[str, Any]:
    try:
        det = detector_registry.ensure_loaded()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    rng = np.random.default_rng(42)
    sample_frames = [rng.integers(0, 255, (360, 640, 3), dtype=np.uint8) for _ in range(frames)]
    result = benchmark_detector(det, sample_frames, warmup=3)
    save_report(
        {"title": f"Hardware Inference Benchmark ({result['model_name']})", **result},
        get_settings().reports_dir,
        "benchmark",
    )
    return result


# --- Reports ---
@router.get("/reports/summary", tags=["reports"])
def get_report_summary(
    period: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return build_report_summary(db, period)


@router.get("/reports/export/csv", tags=["reports"])
def export_report_csv(
    period: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    summary = build_report_summary(db, period)
    csv_text = render_report_csv(summary)
    return StreamingResponse(
        iter([csv_text]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="visiontrack_report_{period}.csv"'},
    )


@router.get("/reports/export/pdf", tags=["reports"])
def export_report_pdf(
    period: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    db: Session = Depends(get_db),
) -> Response:
    summary = build_report_summary(db, period)
    pdf_bytes = render_report_pdf(summary)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="visiontrack_report_{period}.pdf"'},
    )


# --- Settings ---
@router.get("/settings", tags=["settings"])
def get_app_settings(db: Session = Depends(get_db)) -> dict[str, Any]:
    return _read_effective_settings(db)


@router.patch("/settings", tags=["settings"])
def update_app_settings(payload: AppSettingsUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    updates = payload.model_dump(exclude_none=True)
    for k, v in updates.items():
        row = db.get(AppSetting, k)
        if row is None:
            db.add(AppSetting(key=k, value_json={"value": v}))
        else:
            row.value_json = {"value": v}
    db.commit()
    return _read_effective_settings(db)


@router.post("/settings/retention/cleanup", tags=["settings"])
def run_retention_cleanup(db: Session = Depends(get_db)) -> dict[str, Any]:
    eff = _read_effective_settings(db)
    return cleanup_expired_videos(db, int(eff["video_retention_days"]))
