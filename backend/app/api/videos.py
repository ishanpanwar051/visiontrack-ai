"""Uploaded video analysis, progress polling, annotated MP4 download, and CSV export APIs."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.security import (
    build_safe_storage_path,
    sanitize_display_filename,
    validate_video_extension,
)
from backend.app.database.session import get_db
from backend.app.models.entities import VideoSession
from backend.app.schemas.domain import VideoSessionResponse
from backend.app.services.video_job_service import video_job_service

router = APIRouter(prefix="/videos", tags=["videos"])


def _serialize(s: VideoSession) -> VideoSessionResponse:
    has_annot = bool(s.annotated_path and Path(s.annotated_path).is_file())
    return VideoSessionResponse(
        id=s.id,
        camera_id=s.camera_id,
        source_type=s.source_type,
        original_filename=s.original_filename,
        file_size_bytes=s.file_size_bytes,
        status=s.status,
        progress_pct=s.progress_pct,
        processed_frames=s.processed_frames,
        total_frames=s.total_frames,
        fps_measured=s.fps_measured,
        avg_inference_ms=s.avg_inference_ms,
        summary=s.summary_json or {},
        error_message=s.error_message,
        start_time=s.start_time,
        end_time=s.end_time,
        has_annotated_video=has_annot,
    )


@router.post("/upload", response_model=VideoSessionResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_video(
    file: UploadFile = File(...),
    tracker: str = Form(default="bytetrack"),
    confidence: float = Form(default=0.25),
    imgsz: int = Form(default=960),
    frame_skip: int = Form(default=1),
    blur_faces: bool = Form(default=False),
    db: Session = Depends(get_db),
) -> VideoSessionResponse:
    settings = get_settings()
    try:
        ext = validate_video_extension(file.filename or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if tracker.lower() not in ("bytetrack", "botsort"):
        raise HTTPException(status_code=400, detail="tracker must be 'bytetrack' or 'botsort'.")

    dest = build_safe_storage_path(settings.uploads_dir, ext)
    total_bytes = 0
    try:
        with dest.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > settings.max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds maximum allowed size ({settings.max_upload_mb} MB).",
                    )
                out.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        # Validate that OpenCV can actually open the uploaded stream
        cap = cv2.VideoCapture(str(dest))
        opened = cap.isOpened()
        frame_count = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
        cap.release()
        if not opened:
            raise HTTPException(status_code=400, detail="Invalid or unreadable video file.")
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    except Exception as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Upload validation failed: {exc}") from exc

    sess = VideoSession(
        source_type="upload",
        original_filename=sanitize_display_filename(file.filename or "upload.mp4"),
        file_path=str(dest),
        file_size_bytes=total_bytes,
        status="queued",
        total_frames=frame_count,
        progress_pct=0.0,
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)

    video_job_service.enqueue(
        sess.id,
        tracker_name=tracker.lower(),
        confidence=max(0.05, min(0.95, float(confidence))),
        imgsz=max(320, min(1280, int(imgsz))),
        frame_skip=max(1, min(10, int(frame_skip))),
        blur_faces=bool(blur_faces),
    )
    return _serialize(sess)


@router.get("", response_model=list[VideoSessionResponse])
def list_videos(db: Session = Depends(get_db)) -> list[VideoSessionResponse]:
    rows = db.scalars(
        select(VideoSession)
        .where(VideoSession.source_type == "upload")
        .order_by(VideoSession.id.desc())
    ).all()
    return [_serialize(r) for r in rows]


@router.get("/{video_id}/status", response_model=VideoSessionResponse)
def get_video_status(video_id: int, db: Session = Depends(get_db)) -> VideoSessionResponse:
    sess = db.get(VideoSession, video_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Video session not found.")
    return _serialize(sess)


@router.get("/{video_id}/results", response_model=VideoSessionResponse)
def get_video_results(video_id: int, db: Session = Depends(get_db)) -> VideoSessionResponse:
    sess = db.get(VideoSession, video_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Video session not found.")
    return _serialize(sess)


@router.get("/{video_id}/download")
def download_annotated_video(video_id: int, db: Session = Depends(get_db)) -> FileResponse:
    sess = db.get(VideoSession, video_id)
    if sess is None or not sess.annotated_path or not Path(sess.annotated_path).is_file():
        raise HTTPException(status_code=404, detail="Annotated video not available.")
    dl_name = f"annotated_{sess.original_filename or f'session_{video_id}.mp4'}"
    if not dl_name.lower().endswith(".mp4"):
        dl_name += ".mp4"
    return FileResponse(path=sess.annotated_path, media_type="video/mp4", filename=dl_name)


@router.get("/{video_id}/export/csv")
def export_video_csv(video_id: int, db: Session = Depends(get_db)) -> StreamingResponse:
    sess = db.get(VideoSession, video_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Video session not found.")
    counts = (sess.summary_json or {}).get("counts", {})
    by_cls = counts.get("by_class", {})
    ent = counts.get("entry_by_class", {})
    ext = counts.get("exit_by_class", {})

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["session_id", "filename", "object_class", "total_count", "entry_count", "exit_count"])
    for cname in sorted(set(by_cls) | set(ent) | set(ext)):
        writer.writerow([sess.id, sess.original_filename, cname, by_cls.get(cname, 0), ent.get(cname, 0), ext.get(cname, 0)])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="visiontrack_session_{video_id}.csv"'},
    )


@router.delete("/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_video(video_id: int, db: Session = Depends(get_db)) -> Response:
    sess = db.get(VideoSession, video_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Video session not found.")
    for pstr in (sess.file_path, sess.annotated_path):
        if pstr:
            Path(pstr).unlink(missing_ok=True)
    db.delete(sess)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
