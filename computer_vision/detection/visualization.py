"""OpenCV rendering helpers for detections, tracks, zones, lines, heatmaps, and HUD."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import cv2
import numpy as np

from .constants import CLASS_COLORS_BGR, display_name


def _draw_label(
    frame: np.ndarray,
    text: str,
    x: int,
    y: int,
    color: tuple[int, int, int],
) -> None:
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.48
    thickness = 1
    (tw, th), baseline = cv2.getTextSize(text, font, scale, thickness)
    top = max(0, y - th - baseline - 4)
    cv2.rectangle(frame, (x, top), (x + tw + 8, top + th + baseline + 4), color, -1)
    cv2.putText(
        frame,
        text,
        (x + 4, top + th + 1),
        font,
        scale,
        (12, 16, 22),
        thickness,
        cv2.LINE_AA,
    )


def draw_detections(frame: np.ndarray, detections: Sequence[Any]) -> np.ndarray:
    """Draw plain YOLO detections (used when tracker has not assigned IDs)."""
    for det in detections:
        x1, y1, x2, y2 = (int(v) for v in det.bbox)
        color = CLASS_COLORS_BGR.get(det.class_name, (200, 200, 200))
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        label = f"{display_name(det.class_name)} {det.confidence:.2f}"
        _draw_label(frame, label, max(0, x1), max(16, y1), color)
    return frame


def draw_tracks(
    frame: np.ndarray,
    tracks: Sequence[Any],
    *,
    show_trajectories: bool = True,
    show_confidence: bool = True,
) -> np.ndarray:
    """Draw tracked bounding boxes, IDs, confidence, speed, and trajectory trails."""
    for tr in tracks:
        x1, y1, x2, y2 = (int(v) for v in tr.bbox)
        color = CLASS_COLORS_BGR.get(tr.class_name, (200, 200, 200))

        if show_trajectories and len(tr.history) >= 2:
            pts = np.array([(int(p[0]), int(p[1])) for p in tr.history], dtype=np.int32)
            cv2.polylines(frame, [pts], isClosed=False, color=color, thickness=2, lineType=cv2.LINE_AA)

        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        parts = [f"#{tr.track_id}", display_name(tr.class_name)]
        if show_confidence:
            parts.append(f"{tr.confidence:.2f}")
        if getattr(tr, "speed_kmh", None) is not None:
            parts.append(f"{tr.speed_kmh:.0f}km/h")
        _draw_label(frame, " ".join(parts), max(0, x1), max(16, y1), color)
    return frame


def draw_zones_and_lines(
    frame: np.ndarray,
    zones: Sequence[dict[str, Any]],
    *,
    intruded_zone_ids: set[int] | None = None,
) -> np.ndarray:
    """Draw configured polygon zones and directed counting lines."""
    h, w = frame.shape[:2]
    intruded = intruded_zone_ids or set()
    overlay = frame.copy()

    for zone in zones:
        pts_raw = zone.get("polygon_coordinates") or []
        if not pts_raw:
            continue
        coord_space = zone.get("coord_space", "normalized")
        pts: list[tuple[int, int]] = []
        for p in pts_raw:
            px, py = float(p[0]), float(p[1])
            if coord_space == "normalized" and 0.0 <= px <= 1.0 and 0.0 <= py <= 1.0:
                pts.append((int(px * w), int(py * h)))
            else:
                pts.append((int(px), int(py)))

        ztype = zone.get("zone_type", "restricted")
        zid = int(zone.get("id", -1))
        name = str(zone.get("zone_name", ztype))

        if ztype == "counting_line" and len(pts) >= 2:
            p1, p2 = pts[0], pts[1]
            cv2.line(frame, p1, p2, (56, 224, 246), 2, cv2.LINE_AA)
            cv2.circle(frame, p1, 4, (56, 224, 246), -1)
            cv2.circle(frame, p2, 4, (56, 224, 246), -1)
            mid = ((p1[0] + p2[0]) // 2, (p1[1] + p2[1]) // 2)
            # Small normal arrow indicating entry side
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            length = max(1.0, (dx * dx + dy * dy) ** 0.5)
            nx, ny = -dy / length, dx / length
            tip = (int(mid[0] + nx * 24), int(mid[1] + ny * 24))
            cv2.arrowedLine(frame, mid, tip, (94, 212, 134), 2, tipLength=0.35)
            cv2.putText(frame, name, (mid[0] + 6, max(16, mid[1] - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (56, 224, 246), 1, cv2.LINE_AA)
        elif len(pts) >= 3:
            arr = np.array(pts, dtype=np.int32)
            if ztype == "restricted":
                color = (64, 72, 240) if zid in intruded else (64, 152, 245)
            elif ztype == "crowd":
                color = (232, 180, 64)
            else:
                color = (180, 140, 240)
            cv2.fillPoly(overlay, [arr], color)
            cv2.polylines(frame, [arr], isClosed=True, color=color, thickness=2, lineType=cv2.LINE_AA)
            x0, y0 = pts[0]
            cv2.putText(frame, name, (x0 + 4, max(16, y0 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.48, color, 1, cv2.LINE_AA)

    cv2.addWeighted(overlay, 0.16, frame, 0.84, 0, frame)
    return frame


def blend_heatmap(frame: np.ndarray, heatmap_bgr: np.ndarray | None, alpha: float = 0.38) -> np.ndarray:
    """Blend a rendered heatmap BGR image onto the live frame."""
    if heatmap_bgr is None:
        return frame
    h, w = frame.shape[:2]
    hm = cv2.resize(heatmap_bgr, (w, h), interpolation=cv2.INTER_LINEAR) if heatmap_bgr.shape[:2] != (h, w) else heatmap_bgr
    return cv2.addWeighted(frame, 1.0 - alpha, hm, alpha, 0)


def draw_hud(
    frame: np.ndarray,
    *,
    fps: float,
    inference_ms: float,
    active_tracks: int,
    crowd_level: str | None = None,
    tracker_name: str = "",
) -> np.ndarray:
    """Minimal enterprise corner telemetry overlay."""
    text = f"FPS {fps:4.1f} | {inference_ms:4.1f}ms | IDs {active_tracks}"
    if tracker_name:
        text += f" | {tracker_name.upper()}"
    if crowd_level:
        text += f" | Crowd {crowd_level}"
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), _ = cv2.getTextSize(text, font, 0.48, 1)
    cv2.rectangle(frame, (8, 8), (tw + 20, th + 20), (12, 15, 20), -1)
    cv2.rectangle(frame, (8, 8), (tw + 20, th + 20), (48, 56, 68), 1)
    cv2.putText(frame, text, (14, th + 13), font, 0.48, (226, 232, 240), 1, cv2.LINE_AA)
    return frame
