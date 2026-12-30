"""Zone, counting line, alert, video, model, and settings schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ZoneConfigSchema(BaseModel):
    active: bool = True
    monitored_classes: list[str] = Field(default_factory=list)
    invert_direction: bool = False
    allowed_direction_deg: float | None = Field(default=None, ge=0.0, le=360.0)
    angle_tolerance_deg: float = Field(default=60.0, ge=10.0, le=175.0)
    low_max: int = Field(default=5, ge=0)
    medium_max: int = Field(default=15, ge=1)
    high_max: int = Field(default=30, ge=2)


class ZoneCreate(BaseModel):
    camera_id: int | None = None
    zone_name: str = Field(..., min_length=1, max_length=120)
    polygon_coordinates: list[list[float]] = Field(..., min_length=2)
    coord_space: Literal["normalized", "pixel"] = "normalized"
    zone_type: Literal["restricted", "counting_line", "crowd", "direction"] = "restricted"
    config: ZoneConfigSchema = Field(default_factory=ZoneConfigSchema)

    @model_validator(mode="after")
    def validate_vertices(self) -> ZoneCreate:
        for pt in self.polygon_coordinates:
            if len(pt) != 2:
                raise ValueError("Each coordinate must be a [x, y] pair.")
        if self.zone_type == "counting_line" and len(self.polygon_coordinates) != 2:
            raise ValueError("A counting_line requires exactly 2 points.")
        if self.zone_type != "counting_line" and len(self.polygon_coordinates) < 3:
            raise ValueError(f"Zone type '{self.zone_type}' requires at least 3 polygon vertices.")
        return self


class ZoneUpdate(BaseModel):
    camera_id: int | None = None
    zone_name: str | None = Field(default=None, min_length=1, max_length=120)
    polygon_coordinates: list[list[float]] | None = None
    coord_space: Literal["normalized", "pixel"] | None = None
    zone_type: Literal["restricted", "counting_line", "crowd", "direction"] | None = None
    config: ZoneConfigSchema | None = None


class ZoneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    camera_id: int | None
    zone_name: str
    polygon_coordinates: list[list[float]]
    coord_space: str
    zone_type: str
    config: dict[str, Any]
    created_at: datetime


class AlertUpdate(BaseModel):
    status: Literal["unread", "read", "resolved"]


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    alert_type: str
    severity: str
    description: str
    camera_id: int | None
    session_id: int | None
    tracking_id: int | None
    status: str
    created_at: datetime
    resolved_at: datetime | None


class VideoSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    camera_id: int | None
    source_type: str
    original_filename: str | None
    file_size_bytes: int | None
    status: str
    progress_pct: float
    processed_frames: int
    total_frames: int
    fps_measured: float | None
    avg_inference_ms: float | None
    summary: dict[str, Any]
    error_message: str | None
    start_time: datetime
    end_time: datetime | None
    has_annotated_video: bool = False


class ModelSwitchRequest(BaseModel):
    weights_name: str = Field(..., min_length=3, max_length=120)
    device: Literal["auto", "cpu", "cuda", "cuda:0"] | None = None


class ModelConfigUpdate(BaseModel):
    confidence_threshold: float | None = Field(default=None, ge=0.05, le=0.95)
    image_size: int | None = Field(default=None, ge=160, le=1280)
    class_filter: list[str] | None = None


class AppSettingsUpdate(BaseModel):
    default_tracker: Literal["bytetrack", "botsort"] | None = None
    frame_skip: int | None = Field(default=None, ge=1, le=10)
    privacy_blur_faces: bool | None = None
    video_retention_days: int | None = Field(default=None, ge=1, le=365)
    crowd_low_max: int | None = Field(default=None, ge=0)
    crowd_medium_max: int | None = Field(default=None, ge=1)
    crowd_high_max: int | None = Field(default=None, ge=2)
