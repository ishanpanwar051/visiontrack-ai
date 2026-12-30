"""Camera and calibration Pydantic schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CameraConfigSchema(BaseModel):
    confidence: float = Field(default=0.35, ge=0.05, le=0.95)
    imgsz: int = Field(default=640, ge=160, le=1280)
    tracker: Literal["bytetrack", "botsort"] = "bytetrack"
    frame_skip: int = Field(default=1, ge=1, le=10)
    class_filter: list[str] = Field(default_factory=list)
    blur_faces: bool = False
    show_trajectories: bool = True
    show_heatmap: bool = False


class CameraCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    source: str = Field(..., min_length=1, max_length=512)
    camera_type: Literal["webcam", "usb", "rtsp"] = "webcam"
    width: int = Field(default=640, ge=160, le=3840)
    height: int = Field(default=360, ge=120, le=2160)
    fps: int = Field(default=30, ge=1, le=120)
    config: CameraConfigSchema = Field(default_factory=CameraConfigSchema)


class CameraUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    width: int | None = Field(default=None, ge=160, le=3840)
    height: int | None = Field(default=None, ge=120, le=2160)
    fps: int | None = Field(default=None, ge=1, le=120)
    config: CameraConfigSchema | None = None


class CameraResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    source: str  # Always masked for RTSP credentials
    camera_type: str
    status: str
    width: int
    height: int
    fps: int
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    runtime_fps: float = 0.0
    inference_ms: float = 0.0
    active_tracks: int = 0
    error_message: str | None = None


class CalibrationUpdate(BaseModel):
    mode: Literal["none", "reference_line", "homography"] = "none"
    reference_points: list[list[float]] = Field(default_factory=list)
    distance_meters: float | None = Field(default=None, gt=0)
    world_points: list[list[float]] = Field(default_factory=list)
    speed_limit_kmh: float = Field(default=60.0, gt=0, le=300)
    notes: str = Field(default="", max_length=500)


class CalibrationResponse(BaseModel):
    camera_id: int
    mode: str
    is_calibrated: bool
    reference_points: list[list[float]]
    distance_meters: float | None
    world_points: list[list[float]]
    homography_matrix: list[list[float]] | None
    meters_per_pixel: float | None
    speed_limit_kmh: float
    notes: str
    message: str
