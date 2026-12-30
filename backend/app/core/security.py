"""Security utilities: RTSP credential masking, file upload validation, safe paths."""

from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

from computer_vision.video.camera_source import mask_rtsp_url

ALLOWED_VIDEO_EXTENSIONS: frozenset[str] = frozenset({".mp4", ".avi", ".mov"})
_SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


class CredentialMaskingFilter(logging.Filter):
    """Logging filter that strips RTSP/HTTP user:pass credentials from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = mask_rtsp_url(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(mask_rtsp_url(a) if isinstance(a, str) else a for a in record.args)
            elif isinstance(record.args, dict):
                record.args = {
                    k: mask_rtsp_url(v) if isinstance(v, str) else v for k, v in record.args.items()
                }
        return True


def sanitize_display_filename(filename: str) -> str:
    base = Path(filename or "upload.mp4").name
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned[:120] or "upload.mp4"


def validate_video_extension(filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_VIDEO_EXTENSIONS))
        raise ValueError(f"Unsupported video format '{ext or 'unknown'}'. Allowed: {allowed}.")
    return ext


def build_safe_storage_path(base_dir: Path, ext: str) -> Path:
    base_resolved = base_dir.resolve()
    target = (base_resolved / f"{uuid.uuid4().hex}{ext}").resolve()
    if not str(target).startswith(str(base_resolved)):
        raise ValueError("Unsafe storage path rejected.")
    return target


def validate_camera_source(camera_type: str, source: str) -> str:
    ctype = camera_type.lower().strip()
    raw = (source or "").strip()
    if not raw:
        raise ValueError("Camera source cannot be empty.")
    if ctype in ("webcam", "usb"):
        if not raw.isdigit() or int(raw) < 0 or int(raw) > 32:
            raise ValueError(f"{ctype} source must be a non-negative integer camera index (0-32).")
        return str(int(raw))
    if ctype == "rtsp":
        if not (raw.lower().startswith("rtsp://") or raw.lower().startswith("rtsps://")):
            raise ValueError("RTSP camera source must start with rtsp:// or rtsps://.")
        return raw
    raise ValueError("camera_type must be one of: webcam, usb, rtsp.")
