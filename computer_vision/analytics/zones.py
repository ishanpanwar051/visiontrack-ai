"""Polygon restricted-zone intrusion and wrong-direction movement detection."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from computer_vision.tracking.trajectory import TrackState, angular_difference_deg


@dataclass(slots=True)
class ZoneEvent:
    zone_id: int
    zone_name: str
    event_type: str  # "zone_entry" | "zone_exit" | "wrong_direction"
    track_id: int
    class_name: str
    timestamp: float
    details: str = ""


class ZoneMonitor:
    """Monitors polygon zones for entry, exit, and wrong-direction travel (deduplicated by track ID)."""

    def __init__(self, zones: Sequence[dict[str, Any]] | None = None) -> None:
        self.zones: list[dict[str, Any]] = list(zones or [])
        # (zone_id, track_id) currently inside zone
        self._inside: set[tuple[int, int]] = set()
        # Prevent duplicate entry/wrong-direction alerts per (zone_id, track_id)
        self._alerted_entry: set[tuple[int, int]] = set()
        self._alerted_wrong_dir: set[tuple[int, int]] = set()
        # Current occupant counts by zone_id (all monitored objects & persons)
        self.occupants_by_zone: dict[int, set[int]] = {}
        self.person_counts_by_zone: dict[int, int] = {}
        self.intruded_zone_ids: set[int] = set()

    def set_zones(self, zones: Sequence[dict[str, Any]]) -> None:
        self.zones = list(zones)

    @staticmethod
    def _polygon_px(zone: dict[str, Any], w: int, h: int) -> np.ndarray | None:
        raw = zone.get("polygon_coordinates") or []
        if len(raw) < 3:
            return None
        coord_space = zone.get("coord_space", "normalized")
        pts = []
        for p in raw:
            px, py = float(p[0]), float(p[1])
            if coord_space == "normalized" and 0.0 <= px <= 1.0 and 0.0 <= y_val(p) <= 1.0:
                pts.append([px * w, py * h])
            else:
                pts.append([px, py])
        return np.array(pts, dtype=np.float32)

    def update(
        self,
        tracks: Sequence[TrackState],
        frame_shape: tuple[int, int],
        timestamp: float,
    ) -> list[ZoneEvent]:
        h, w = frame_shape
        events: list[ZoneEvent] = []
        self.intruded_zone_ids.clear()
        self.occupants_by_zone = {}
        self.person_counts_by_zone = {}
        current_inside: set[tuple[int, int]] = set()

        for zone in self.zones:
            ztype = zone.get("zone_type", "restricted")
            if ztype == "counting_line":
                continue
            cfg = zone.get("config") or {}
            if not cfg.get("active", True):
                continue
            poly = self._polygon_px(zone, w, h)
            if poly is None:
                continue

            zid = int(zone.get("id", 0))
            zname = str(zone.get("zone_name", f"Zone {zid}"))
            monitored = cfg.get("monitored_classes") or []
            allowed_dir = cfg.get("allowed_direction_deg")
            tolerance_deg = float(cfg.get("angle_tolerance_deg", 60.0))

            occ: set[int] = set()
            persons = 0
            for tr in tracks:
                if monitored and tr.class_name not in monitored:
                    continue
                fx, fy = tr.footpoint
                inside = cv2.pointPolygonTest(poly, (float(fx), float(fy)), False) >= 0
                if not inside:
                    continue

                occ.add(tr.track_id)
                if tr.class_name == "person":
                    persons += 1
                key = (zid, tr.track_id)
                current_inside.add(key)

                if ztype == "restricted":
                    self.intruded_zone_ids.add(zid)
                    if key not in self._inside and key not in self._alerted_entry:
                        self._alerted_entry.add(key)
                        events.append(
                            ZoneEvent(
                                zone_id=zid,
                                zone_name=zname,
                                event_type="zone_entry",
                                track_id=tr.track_id,
                                class_name=tr.class_name,
                                timestamp=timestamp,
                                details=f"{tr.class_name} (#{tr.track_id}) entered restricted zone '{zname}'.",
                            )
                        )

                if allowed_dir is not None and tr.direction_deg is not None and len(tr.history) >= 6:
                    diff = angular_difference_deg(tr.direction_deg, float(allowed_dir))
                    if diff > tolerance_deg and key not in self._alerted_wrong_dir:
                        self._alerted_wrong_dir.add(key)
                        events.append(
                            ZoneEvent(
                                zone_id=zid,
                                zone_name=zname,
                                event_type="wrong_direction",
                                track_id=tr.track_id,
                                class_name=tr.class_name,
                                timestamp=timestamp,
                                details=(
                                    f"{tr.class_name} (#{tr.track_id}) moved at {tr.direction_deg:.0f}° "
                                    f"(allowed {float(allowed_dir):.0f}° ± {tolerance_deg:.0f}°) in '{zname}'."
                                ),
                            )
                        )

            self.occupants_by_zone[zid] = occ
            self.person_counts_by_zone[zid] = persons

        # Emit exit events for tracks that were inside a restricted zone and left
        active_zone_names = {int(z.get("id", 0)): str(z.get("zone_name", "")) for z in self.zones}
        for key in self._inside - current_inside:
            zid, tid = key
            events.append(
                ZoneEvent(
                    zone_id=zid,
                    zone_name=active_zone_names.get(zid, f"Zone {zid}"),
                    event_type="zone_exit",
                    track_id=tid,
                    class_name="object",
                    timestamp=timestamp,
                    details=f"Track #{tid} exited zone '{active_zone_names.get(zid, zid)}'.",
                )
            )
        self._inside = current_inside
        return events

    def reset(self) -> None:
        self._inside.clear()
        self._alerted_entry.clear()
        self._alerted_wrong_dir.clear()
        self.occupants_by_zone.clear()
        self.person_counts_by_zone.clear()
        self.intruded_zone_ids.clear()


def y_val(pt: Sequence[float]) -> float:
    return float(pt[1])
