"""Low-memory movement heatmap accumulator and stationary/movement summary."""

from __future__ import annotations

from collections.abc import Sequence

import cv2
import numpy as np

from computer_vision.tracking.trajectory import TrackState


class HeatmapAccumulator:
    """Maintains a compact float32 footpoint density grid (default 160x90) for RAM efficiency."""

    def __init__(self, grid_width: int = 160, grid_height: int = 90, decay: float = 0.999) -> None:
        self.grid_width = grid_width
        self.grid_height = grid_height
        self.decay = decay
        self.grid = np.zeros((grid_height, grid_width), dtype=np.float32)
        self.samples = 0

    def update(self, tracks: Sequence[TrackState], frame_shape: tuple[int, int], *, class_filter: str | None = None) -> None:
        h, w = frame_shape
        if h <= 0 or w <= 0:
            return
        if self.decay < 1.0:
            self.grid *= self.decay
        sx = self.grid_width / float(w)
        sy = self.grid_height / float(h)
        for tr in tracks:
            if class_filter and tr.class_name != class_filter:
                continue
            fx, fy = tr.footpoint
            gx = int(np.clip(fx * sx, 0, self.grid_width - 1))
            gy = int(np.clip(fy * sy, 0, self.grid_height - 1))
            self.grid[gy, gx] += 1.0
            self.samples += 1

    def render_bgr(self, out_size: tuple[int, int] | None = None) -> np.ndarray | None:
        """Render heatmap as a smoothed COLORMAP_JET BGR image, or None if empty."""
        if self.samples == 0 or float(self.grid.max()) <= 1e-6:
            return None
        blurred = cv2.GaussianBlur(self.grid, (0, 0), sigmaX=4.0, sigmaY=4.0)
        norm = cv2.normalize(blurred, None, 0, 255, cv2.NORM_MINMAX)
        colored = cv2.applyColorMap(norm.astype(np.uint8), cv2.COLORMAP_JET)
        if out_size is not None:
            colored = cv2.resize(colored, out_size, interpolation=cv2.INTER_LINEAR)
        return colored

    def encode_png(self, out_size: tuple[int, int] = (640, 360)) -> bytes | None:
        bgr = self.render_bgr(out_size=out_size)
        if bgr is None:
            return None
        ok, buf = cv2.imencode(".png", bgr)
        return buf.tobytes() if ok else None

    def reset(self) -> None:
        self.grid.fill(0.0)
        self.samples = 0
