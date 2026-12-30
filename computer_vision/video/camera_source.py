"""Camera and video file source abstractions with credential masking."""

from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)

_RTSP_CRED_RE = re.compile(r"((?:rtsp|rtsps|http|https)://)([^/@:\s]+):([^/@\s]+)@")


def mask_rtsp_url(source: str) -> str:
    """Redact username:password credentials from RTSP/HTTP URLs before logging or returning."""
    if not source:
        return source
    return _RTSP_CRED_RE.sub(r"\1***:***@", str(source))


class CameraSourceError(RuntimeError):
    """Raised when a camera or video source cannot be opened or loses connection."""


class VideoSource(ABC):
    """Common interface for webcam, USB, RTSP, and video-file inputs."""

    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def read(self) -> tuple[bool, np.ndarray | None]: ...

    @abstractmethod
    def release(self) -> None: ...

    @property
    @abstractmethod
    def is_opened(self) -> bool: ...


class OpenCVSource(VideoSource):
    """Base OpenCV VideoCapture wrapper with safe resource cleanup."""

    def __init__(
        self,
        source: int | str,
        *,
        width: int | None = None,
        height: int | None = None,
        fps: int | None = None,
        label: str = "source",
    ) -> None:
        self.source = source
        self.width = width
        self.height = height
        self.fps = fps
        self.label = mask_rtsp_url(label)
        self._cap: cv2.VideoCapture | None = None

    def open(self) -> None:
        self.release()
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            cap.release()
            raise CameraSourceError(f"Unable to open video source '{self.label}'.")
        if isinstance(self.source, int):
            if self.width:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(self.width))
            if self.height:
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(self.height))
            if self.fps:
                cap.set(cv2.CAP_PROP_FPS, int(self.fps))
        self._cap = cap

    def read(self) -> tuple[bool, np.ndarray | None]:
        if self._cap is None or not self._cap.isOpened():
            return False, None
        ok, frame = self._cap.read()
        return (bool(ok), frame if ok else None)

    def release(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            finally:
                self._cap = None

    @property
    def is_opened(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    @property
    def reported_fps(self) -> float:
        if self._cap is None:
            return 0.0
        val = float(self._cap.get(cv2.CAP_PROP_FPS) or 0.0)
        return val if 0.5 <= val <= 240.0 else 25.0

    @property
    def frame_count(self) -> int:
        if self._cap is None:
            return 0
        return max(0, int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0))

    @property
    def resolution(self) -> tuple[int, int]:
        if self._cap is None:
            return (0, 0)
        return (
            int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0),
            int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0),
        )


class WebcamSource(OpenCVSource):
    def __init__(self, index: int = 0, *, width: int = 640, height: int = 360, fps: int = 30) -> None:
        super().__init__(int(index), width=width, height=height, fps=fps, label=f"webcam:{index}")


class USBSource(OpenCVSource):
    def __init__(self, index: int = 1, *, width: int = 640, height: int = 360, fps: int = 30) -> None:
        super().__init__(int(index), width=width, height=height, fps=fps, label=f"usb:{index}")


class RTSPSource(OpenCVSource):
    def __init__(self, url: str) -> None:
        super().__init__(str(url), label=mask_rtsp_url(url))


class VideoFileSource(OpenCVSource):
    def __init__(self, path: str | Path) -> None:
        p = Path(path)
        if not p.is_file():
            raise CameraSourceError(f"Video file not found: {p.name}")
        super().__init__(str(p), label=p.name)


def create_video_source(
    camera_type: str,
    source: str,
    *,
    width: int | None = 640,
    height: int | None = 360,
    fps: int | None = 30,
) -> VideoSource:
    ctype = camera_type.lower().strip()
    if ctype == "webcam":
        idx = int(source) if str(source).isdigit() else 0
        return WebcamSource(idx, width=width or 640, height=height or 360, fps=fps or 30)
    if ctype == "usb":
        idx = int(source) if str(source).isdigit() else 1
        return USBSource(idx, width=width or 640, height=height or 360, fps=fps or 30)
    if ctype == "rtsp":
        return RTSPSource(source)
    return VideoFileSource(source)


def probe_local_cameras(max_index: int = 4) -> list[dict[str, object]]:
    """Probe local camera indices safely without raising if none exist."""
    found: list[dict[str, object]] = []
    for idx in range(max_index):
        cap = cv2.VideoCapture(idx)
        try:
            if cap.isOpened():
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                found.append({"index": idx, "width": w, "height": h, "available": True})
        finally:
            cap.release()
    return found
