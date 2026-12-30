"""Environment-based application configuration."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "VisionTrack AI"
    app_env: str = "development"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    database_url: str = "sqlite:///./storage/visiontrack.db"
    storage_dir: str = "./storage"
    max_upload_mb: int = 250
    video_retention_days: int = 7

    model_weights: str = "models/weights/yolo11s.pt"
    confidence_threshold: float = 0.25
    image_size: int = 640
    live_width: int = 640
    live_height: int = 360
    frame_skip: int = 1
    default_tracker: str = "bytetrack"
    device: str = "auto"
    privacy_blur_faces: bool = False
    max_trajectory_points: int = 60
    stationary_seconds: float = 5.0
    stationary_epsilon_px: float = 12.0

    crowd_low_max: int = 5
    crowd_medium_max: int = 15
    crowd_high_max: int = 30

    reports_dir: str = "./reports/generated"
    models_dir: str = "./models/weights"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def uploads_dir(self) -> Path:
        p = Path(self.storage_dir) / "uploads"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def outputs_dir(self) -> Path:
        p = Path(self.storage_dir) / "outputs"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def max_upload_bytes(self) -> int:
        return max(1, int(self.max_upload_mb)) * 1024 * 1024

    def ensure_dirs(self) -> None:
        Path(self.storage_dir).mkdir(parents=True, exist_ok=True)
        _ = self.uploads_dir
        _ = self.outputs_dir
        Path(self.reports_dir).mkdir(parents=True, exist_ok=True)
        Path(self.models_dir).mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    s.ensure_dirs()
    return s
