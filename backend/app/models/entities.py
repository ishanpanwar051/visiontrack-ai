"""SQLAlchemy ORM entities for VisionTrack AI (portable across SQLite and PostgreSQL)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    source: Mapped[str] = mapped_column(String(512), nullable=False)  # Never returned raw for RTSP
    camera_type: Mapped[str] = mapped_column(String(32), nullable=False, default="webcam")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="stopped")
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=640)
    height: Mapped[int] = mapped_column(Integer, nullable=False, default=360)
    fps: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    calibration: Mapped[CameraCalibrationRecord | None] = relationship(
        back_populates="camera", uselist=False, cascade="all, delete-orphan"
    )
    sessions: Mapped[list[VideoSession]] = relationship(back_populates="camera")
    zones: Mapped[list[Zone]] = relationship(back_populates="camera", cascade="all, delete-orphan")


class CameraCalibrationRecord(Base):
    __tablename__ = "camera_calibrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), unique=True, nullable=False)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    reference_points_json: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False, default=list)
    distance_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    world_points_json: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False, default=list)
    homography_json: Mapped[list[list[float]] | None] = mapped_column(JSON, nullable=True)
    speed_limit_kmh: Mapped[float] = mapped_column(Float, nullable=False, default=60.0)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    camera: Mapped[Camera] = relationship(back_populates="calibration")


class VideoSession(Base):
    __tablename__ = "video_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="live")  # live | upload
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    annotated_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    progress_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    processed_frames: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_frames: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fps_measured: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_inference_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    camera: Mapped[Camera | None] = relationship(back_populates="sessions")


class DetectionRecord(Base):
    __tablename__ = "detections"
    __table_args__ = (Index("ix_detections_session_ts", "session_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("video_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    tracking_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    object_class: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    bounding_box: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class TrackingHistory(Base):
    __tablename__ = "tracking_history"
    __table_args__ = (Index("ix_tracking_session_tid", "session_id", "tracking_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tracking_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("video_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    object_class: Mapped[str] = mapped_column(String(64), nullable=False, default="object")
    position_x: Mapped[float] = mapped_column(Float, nullable=False)
    position_y: Mapped[float] = mapped_column(Float, nullable=False)
    speed_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class AnalyticsRecord(Base):
    __tablename__ = "analytics"
    __table_args__ = (Index("ix_analytics_session_ts", "session_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("video_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    object_class: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    entry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    crowd_level: Mapped[str | None] = mapped_column(String(32), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (Index("ix_alerts_status_created", "status", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="medium", index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("video_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    tracking_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="unread", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Zone(Base):
    __tablename__ = "zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[int | None] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=True, index=True)
    zone_name: Mapped[str] = mapped_column(String(120), nullable=False)
    polygon_coordinates: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False)
    coord_space: Mapped[str] = mapped_column(String(16), nullable=False, default="normalized")
    zone_type: Mapped[str] = mapped_column(String(32), nullable=False, default="restricted")
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    camera: Mapped[Camera | None] = relationship(back_populates="zones")


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
