"""Camera management, live MJPEG streaming, heatmap, tracks, calibration, and zones APIs."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.security import validate_camera_source
from backend.app.database.session import get_db
from backend.app.models.entities import Camera, CameraCalibrationRecord, Zone
from backend.app.schemas.cameras import (
    CalibrationResponse,
    CalibrationUpdate,
    CameraCreate,
    CameraResponse,
    CameraUpdate,
)
from backend.app.schemas.domain import ZoneCreate, ZoneResponse, ZoneUpdate
from backend.app.services.camera_manager import camera_manager
from computer_vision.calibration.calibrator import CameraCalibration
from computer_vision.video.camera_source import mask_rtsp_url, probe_local_cameras

router = APIRouter(tags=["cameras", "zones"])


def _serialize_camera(cam: Camera) -> CameraResponse:
    rt = camera_manager.get_runtime(cam.id)
    safe_source = mask_rtsp_url(cam.source) if cam.camera_type == "rtsp" else cam.source
    return CameraResponse(
        id=cam.id,
        name=cam.name,
        source=safe_source,
        camera_type=cam.camera_type,
        status=cam.status,
        width=cam.width,
        height=cam.height,
        fps=cam.fps,
        config=cam.config_json or {},
        created_at=cam.created_at,
        updated_at=cam.updated_at,
        runtime_fps=round(rt.runtime_fps, 2) if rt else 0.0,
        inference_ms=round(rt.inference_ms, 2) if rt else 0.0,
        active_tracks=rt.active_tracks if rt else 0,
        error_message=rt.error_message if rt else None,
    )


def _serialize_zone(z: Zone) -> ZoneResponse:
    return ZoneResponse(
        id=z.id,
        camera_id=z.camera_id,
        zone_name=z.zone_name,
        polygon_coordinates=z.polygon_coordinates,
        coord_space=z.coord_space,
        zone_type=z.zone_type,
        config=z.config_json or {},
        created_at=z.created_at,
    )


@router.get("/cameras/probe")
def probe_cameras() -> dict[str, Any]:
    return {"cameras": probe_local_cameras(max_index=4)}


@router.get("/cameras", response_model=list[CameraResponse])
def list_cameras(db: Session = Depends(get_db)) -> list[CameraResponse]:
    cams = db.scalars(select(Camera).order_by(Camera.id.asc())).all()
    return [_serialize_camera(c) for c in cams]


@router.post("/cameras", response_model=CameraResponse, status_code=status.HTTP_201_CREATED)
def create_camera(payload: CameraCreate, db: Session = Depends(get_db)) -> CameraResponse:
    try:
        validated_source = validate_camera_source(payload.camera_type, payload.source)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    cam = Camera(
        name=payload.name.strip(),
        source=validated_source,
        camera_type=payload.camera_type,
        status="stopped",
        width=payload.width,
        height=payload.height,
        fps=payload.fps,
        config_json=payload.config.model_dump(),
    )
    db.add(cam)
    db.commit()
    db.refresh(cam)
    return _serialize_camera(cam)


@router.get("/cameras/{camera_id}", response_model=CameraResponse)
def get_camera(camera_id: int, db: Session = Depends(get_db)) -> CameraResponse:
    cam = db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found.")
    return _serialize_camera(cam)


@router.patch("/cameras/{camera_id}", response_model=CameraResponse)
def update_camera(camera_id: int, payload: CameraUpdate, db: Session = Depends(get_db)) -> CameraResponse:
    cam = db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found.")
    if payload.name is not None:
        cam.name = payload.name.strip()
    if payload.width is not None:
        cam.width = payload.width
    if payload.height is not None:
        cam.height = payload.height
    if payload.fps is not None:
        cam.fps = payload.fps
    if payload.config is not None:
        cam.config_json = payload.config.model_dump()
        camera_manager.update_config(camera_id, cam.config_json)
    db.commit()
    db.refresh(cam)
    return _serialize_camera(cam)


@router.delete("/cameras/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_camera(camera_id: int, db: Session = Depends(get_db)) -> Response:
    cam = db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found.")
    camera_manager.stop_camera(camera_id)
    db.delete(cam)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/cameras/{camera_id}/start", response_model=CameraResponse)
def start_camera(camera_id: int, db: Session = Depends(get_db)) -> CameraResponse:
    cam = db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found.")
    try:
        camera_manager.start_camera(camera_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    db.expire_all()
    cam = db.get(Camera, camera_id)
    assert cam is not None
    return _serialize_camera(cam)


@router.post("/cameras/{camera_id}/stop", response_model=CameraResponse)
def stop_camera(camera_id: int, db: Session = Depends(get_db)) -> CameraResponse:
    cam = db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found.")
    camera_manager.stop_camera(camera_id)
    db.expire_all()
    cam = db.get(Camera, camera_id)
    assert cam is not None
    return _serialize_camera(cam)


@router.post("/cameras/{camera_id}/counters/reset")
def reset_camera_counters(camera_id: int, db: Session = Depends(get_db)) -> dict[str, bool]:
    if db.get(Camera, camera_id) is None:
        raise HTTPException(status_code=404, detail="Camera not found.")
    camera_manager.reset_counters(camera_id)
    return {"ok": True}


@router.get("/cameras/{camera_id}/tracks")
def get_camera_tracks(camera_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    if db.get(Camera, camera_id) is None:
        raise HTTPException(status_code=404, detail="Camera not found.")
    return {"camera_id": camera_id, "tracks": camera_manager.get_tracks(camera_id)}


@router.get("/cameras/{camera_id}/heatmap")
def get_camera_heatmap(
    camera_id: int,
    kind: str = Query(default="movement", pattern="^(movement|crowd)$"),
) -> Response:
    png = camera_manager.get_heatmap_png(camera_id, kind=kind)
    if png is None:
        raise HTTPException(status_code=404, detail="Heatmap unavailable (no active detections yet).")
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/cameras/{camera_id}/stream")
async def stream_camera(camera_id: int) -> StreamingResponse:
    if camera_manager.get_runtime(camera_id) is None:
        raise HTTPException(status_code=404, detail="Camera is not currently streaming.")

    async def gen():
        last_seq = -1
        started = time.monotonic()
        while True:
            rt = camera_manager.get_runtime(camera_id)
            if rt is None or rt.stop_event.is_set():
                break
            with rt.lock:
                jpg = rt.latest_jpeg
                seq = rt.latest_frame_seq
            if jpg is not None and seq != last_seq:
                last_seq = seq
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii")
                    + jpg
                    + b"\r\n"
                )
            elif time.monotonic() - started > 10.0 and jpg is None:
                break
            await asyncio.sleep(0.03)

    return StreamingResponse(
        gen(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@router.get("/cameras/{camera_id}/calibration", response_model=CalibrationResponse)
def get_calibration(camera_id: int, db: Session = Depends(get_db)) -> CalibrationResponse:
    cam = db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found.")
    rec = db.scalar(select(CameraCalibrationRecord).where(CameraCalibrationRecord.camera_id == camera_id))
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
            "notes": rec.notes,
        }
    )
    return CalibrationResponse(camera_id=camera_id, **cal.to_dict())


@router.put("/cameras/{camera_id}/calibration", response_model=CalibrationResponse)
def update_calibration(
    camera_id: int,
    payload: CalibrationUpdate,
    db: Session = Depends(get_db),
) -> CalibrationResponse:
    cam = db.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found.")

    if payload.mode == "reference_line" and (len(payload.reference_points) != 2 or not payload.distance_meters):
        raise HTTPException(status_code=400, detail="reference_line calibration requires 2 points and distance_meters.")
    if payload.mode == "homography" and (len(payload.reference_points) != 4 or len(payload.world_points) != 4):
        raise HTTPException(status_code=400, detail="homography calibration requires 4 image points and 4 world points.")

    cal = CameraCalibration.from_dict(payload.model_dump())
    rec = db.scalar(select(CameraCalibrationRecord).where(CameraCalibrationRecord.camera_id == camera_id))
    if rec is None:
        rec = CameraCalibrationRecord(camera_id=camera_id)
        db.add(rec)
    rec.mode = cal.mode
    rec.reference_points_json = [list(p) for p in cal.reference_points]
    rec.distance_meters = cal.distance_meters
    rec.world_points_json = [list(p) for p in cal.world_points]
    rec.homography_json = cal.homography_matrix
    rec.speed_limit_kmh = cal.speed_limit_kmh
    rec.notes = cal.notes
    db.commit()
    camera_manager.reload_calibration(camera_id)
    return CalibrationResponse(camera_id=camera_id, **cal.to_dict())


# --- Zones ---
@router.get("/zones", response_model=list[ZoneResponse])
def list_zones(camera_id: int | None = None, db: Session = Depends(get_db)) -> list[ZoneResponse]:
    stmt = select(Zone).order_by(Zone.id.asc())
    if camera_id is not None:
        stmt = stmt.where((Zone.camera_id == camera_id) | (Zone.camera_id.is_(None)))
    return [_serialize_zone(z) for z in db.scalars(stmt).all()]


@router.post("/zones", response_model=ZoneResponse, status_code=status.HTTP_201_CREATED)
def create_zone(payload: ZoneCreate, db: Session = Depends(get_db)) -> ZoneResponse:
    if payload.camera_id is not None and db.get(Camera, payload.camera_id) is None:
        raise HTTPException(status_code=404, detail="Referenced camera not found.")
    z = Zone(
        camera_id=payload.camera_id,
        zone_name=payload.zone_name.strip(),
        polygon_coordinates=payload.polygon_coordinates,
        coord_space=payload.coord_space,
        zone_type=payload.zone_type,
        config_json=payload.config.model_dump(),
    )
    db.add(z)
    db.commit()
    db.refresh(z)
    camera_manager.reload_zones(z.camera_id)
    return _serialize_zone(z)


@router.put("/zones/{zone_id}", response_model=ZoneResponse)
def update_zone(zone_id: int, payload: ZoneUpdate, db: Session = Depends(get_db)) -> ZoneResponse:
    z = db.get(Zone, zone_id)
    if z is None:
        raise HTTPException(status_code=404, detail="Zone not found.")
    if payload.zone_name is not None:
        z.zone_name = payload.zone_name.strip()
    if payload.camera_id is not None:
        z.camera_id = payload.camera_id
    if payload.polygon_coordinates is not None:
        z.polygon_coordinates = payload.polygon_coordinates
    if payload.coord_space is not None:
        z.coord_space = payload.coord_space
    if payload.zone_type is not None:
        z.zone_type = payload.zone_type
    if payload.config is not None:
        z.config_json = payload.config.model_dump()
    db.commit()
    db.refresh(z)
    camera_manager.reload_zones(z.camera_id)
    return _serialize_zone(z)


@router.delete("/zones/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_zone(zone_id: int, db: Session = Depends(get_db)) -> Response:
    z = db.get(Zone, zone_id)
    if z is None:
        raise HTTPException(status_code=404, detail="Zone not found.")
    cid = z.camera_id
    db.delete(z)
    db.commit()
    camera_manager.reload_zones(cid)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
