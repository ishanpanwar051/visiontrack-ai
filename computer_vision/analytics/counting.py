"""Object counting and directed virtual line-crossing detection without double counting."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from computer_vision.detection.constants import COUNTABLE_CLASSES, VEHICLE_CLASSES
from computer_vision.tracking.trajectory import TrackState


@dataclass(slots=True)
class CrossingEvent:
    line_id: int
    line_name: str
    track_id: int
    class_name: str
    direction: str  # "entry" | "exit"
    timestamp: float


def _signed_side(
    point: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
) -> float:
    """2D cross product (p2 - p1) x (point - p1). Positive = left/entry normal side."""
    return (p2[0] - p1[0]) * (point[1] - p1[1]) - (p2[1] - p1[1]) * (point[0] - p1[0])


def _projected_within_segment(
    point: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    margin: float = 0.05,
) -> bool:
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    len_sq = dx * dx + dy * dy
    if len_sq < 1e-6:
        return False
    t = ((point[0] - p1[0]) * dx + (point[1] - p1[1]) * dy) / len_sq
    return -margin <= t <= 1.0 + margin


class LineCrossingCounter:
    """Counts per-class totals and directed entry/exit crossings using tracking IDs."""

    def __init__(self, lines: Sequence[dict[str, Any]] | None = None) -> None:
        self.lines: list[dict[str, Any]] = list(lines or [])
        # Unique IDs observed per class across current session
        self.unique_ids_by_class: dict[str, set[int]] = defaultdict(set)
        self.entry_by_class: dict[str, int] = defaultdict(int)
        self.exit_by_class: dict[str, int] = defaultdict(int)
        self.line_counts: dict[int, dict[str, int]] = {}
        # Hysteresis state: (line_id, track_id) -> last non-zero side (+1 or -1)
        self._last_side: dict[tuple[int, int], int] = {}
        # Prevent double-counting the same ID crossing the same line in the same direction
        self._counted_directions: dict[tuple[int, int], set[str]] = defaultdict(set)

    def set_lines(self, lines: Sequence[dict[str, Any]]) -> None:
        self.lines = list(lines)

    def update(
        self,
        tracks: Sequence[TrackState],
        frame_shape: tuple[int, int],
        timestamp: float,
    ) -> list[CrossingEvent]:
        h, w = frame_shape
        events: list[CrossingEvent] = []

        for tr in tracks:
            self.unique_ids_by_class[tr.class_name].add(tr.track_id)
            if len(tr.history) < 2:
                continue
            prev_pt = (tr.history[-2][0], tr.history[-2][1])
            curr_pt = (tr.history[-1][0], tr.history[-1][1])

            for line in self.lines:
                if line.get("zone_type") != "counting_line":
                    continue
                cfg = line.get("config") or {}
                if not cfg.get("active", True):
                    continue
                monitored = cfg.get("monitored_classes") or list(COUNTABLE_CLASSES)
                if tr.class_name not in monitored:
                    continue
                raw_pts = line.get("polygon_coordinates") or []
                if len(raw_pts) < 2:
                    continue
                coord_space = line.get("coord_space", "normalized")
                p1 = self._to_px(raw_pts[0], w, h, coord_space)
                p2 = self._to_px(raw_pts[1], w, h, coord_space)

                line_len = max(1.0, ((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2) ** 0.5)
                hysteresis = line_len * 3.0  # ~3px perpendicular deadband

                lid = int(line.get("id", 0))
                key = (lid, tr.track_id)

                s_curr = _signed_side(curr_pt, p1, p2)
                if abs(s_curr) < hysteresis:
                    # Wait until object cleanly leaves the deadband to avoid jitter toggles
                    if key not in self._last_side:
                        s_prev = _signed_side(prev_pt, p1, p2)
                        if abs(s_prev) >= hysteresis:
                            self._last_side[key] = 1 if s_prev > 0 else -1
                    continue

                curr_side = 1 if s_curr > 0 else -1
                if key not in self._last_side:
                    s_prev = _signed_side(prev_pt, p1, p2)
                    if abs(s_prev) >= hysteresis:
                        self._last_side[key] = 1 if s_prev > 0 else -1
                    else:
                        self._last_side[key] = curr_side
                        continue

                prev_side = self._last_side[key]
                self._last_side[key] = curr_side
                if prev_side == curr_side:
                    continue
                if not (_projected_within_segment(curr_pt, p1, p2) or _projected_within_segment(prev_pt, p1, p2)):
                    continue

                invert = bool(cfg.get("invert_direction", False))
                # Default: moving from negative side to positive side = entry
                direction = "entry" if (prev_side < 0 and curr_side > 0) else "exit"
                if invert:
                    direction = "exit" if direction == "entry" else "entry"

                if direction in self._counted_directions[key]:
                    continue
                self._counted_directions[key].add(direction)

                if direction == "entry":
                    self.entry_by_class[tr.class_name] += 1
                else:
                    self.exit_by_class[tr.class_name] += 1

                lc = self.line_counts.setdefault(lid, {"entry": 0, "exit": 0})
                lc[direction] += 1

                events.append(
                    CrossingEvent(
                        line_id=lid,
                        line_name=str(line.get("zone_name", f"Line {lid}")),
                        track_id=tr.track_id,
                        class_name=tr.class_name,
                        direction=direction,
                        timestamp=timestamp,
                    )
                )

        return events

    @staticmethod
    def _to_px(
        pt: Sequence[float],
        w: int,
        h: int,
        coord_space: str,
    ) -> tuple[float, float]:
        x, y = float(pt[0]), float(pt[1])
        if coord_space == "normalized" and 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
            return (x * w, y * h)
        return (x, y)

    def summary(self) -> dict[str, Any]:
        totals = {cls: len(ids) for cls, ids in self.unique_ids_by_class.items()}
        total_all = sum(totals.values())
        total_vehicles = sum(totals.get(c, 0) for c in VEHICLE_CLASSES)
        return {
            "total_objects": total_all,
            "person_count": totals.get("person", 0),
            "vehicle_count": total_vehicles,
            "by_class": totals,
            "entry_by_class": dict(self.entry_by_class),
            "exit_by_class": dict(self.exit_by_class),
            "total_entry": sum(self.entry_by_class.values()),
            "total_exit": sum(self.exit_by_class.values()),
            "per_line": self.line_counts,
        }

    def reset(self) -> None:
        self.unique_ids_by_class.clear()
        self.entry_by_class.clear()
        self.exit_by_class.clear()
        self.line_counts.clear()
        self._last_side.clear()
        self._counted_directions.clear()
