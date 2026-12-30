"""Lifecycle manager for active tracks, temporary occlusion, disappearance events, and ID lookup."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from .trajectory import TrackState


@dataclass(slots=True)
class DisappearanceEvent:
    track_id: int
    class_name: str
    last_position: tuple[float, float]
    duration_seconds: float
    timestamp: float


class TrackManager:
    """Tracks active objects and keeps a bounded cache of recently disappeared tracks."""

    def __init__(
        self,
        *,
        max_history: int = 60,
        max_lost_frames: int = 30,
        max_archived_tracks: int = 200,
        stationary_epsilon_px: float = 12.0,
        stationary_seconds: float = 5.0,
    ) -> None:
        self.max_history = max_history
        self.max_lost_frames = max_lost_frames
        self.max_archived_tracks = max_archived_tracks
        self.stationary_epsilon_px = stationary_epsilon_px
        self.stationary_seconds = stationary_seconds
        self.active_tracks: dict[int, TrackState] = {}
        self.archived_tracks: OrderedDict[int, TrackState] = OrderedDict()
        self.seen_track_ids: set[int] = set()
        # Map raw tracker IDs (which can skip numbers for unconfirmed flicker detections)
        # to clean gap-free sequential display IDs (1, 2, 3, ...).
        self._raw_to_display_id: dict[int, int] = {}
        self._next_display_id: int = 1

    def _map_display_id(self, raw_id: int) -> int:
        mapped = self._raw_to_display_id.get(raw_id)
        if mapped is None:
            mapped = self._next_display_id
            self._next_display_id += 1
            self._raw_to_display_id[raw_id] = mapped
        return mapped

    def update(
        self,
        observations: list[dict[str, Any]],
        timestamp: float,
    ) -> tuple[list[TrackState], list[DisappearanceEvent]]:
        """Update track states from tracker observations and return (visible_tracks, disappeared)."""
        seen_this_frame: set[int] = set()
        visible: list[TrackState] = []

        for obs in observations:
            raw_tid = int(obs["track_id"])
            tid = self._map_display_id(raw_tid)
            if tid in seen_this_frame:
                continue  # Prevent duplicate track IDs within the same frame
            seen_this_frame.add(tid)
            bbox = tuple(float(v) for v in obs["bbox"])
            conf = float(obs["confidence"])
            cname = str(obs["class_name"])
            cid = int(obs["class_id"])

            if tid in self.active_tracks:
                st = self.active_tracks[tid]
                st.class_name = cname
                st.class_id = cid
                st.update(
                    bbox,  # type: ignore[arg-type]
                    conf,
                    timestamp,
                    stationary_epsilon_px=self.stationary_epsilon_px,
                    stationary_seconds=self.stationary_seconds,
                )
            else:
                st = TrackState(
                    track_id=tid,
                    class_name=cname,
                    class_id=cid,
                    bbox=bbox,  # type: ignore[arg-type]
                    confidence=conf,
                    first_seen_ts=timestamp,
                    last_seen_ts=timestamp,
                    max_history=self.max_history,
                )
                self.active_tracks[tid] = st
                self.seen_track_ids.add(tid)
            visible.append(st)

        disappeared: list[DisappearanceEvent] = []
        to_remove: list[int] = []
        for tid, st in self.active_tracks.items():
            if tid not in seen_this_frame:
                st.lost_frames += 1
                if st.lost_frames > self.max_lost_frames:
                    st.active = False
                    disappeared.append(
                        DisappearanceEvent(
                            track_id=tid,
                            class_name=st.class_name,
                            last_position=st.center,
                            duration_seconds=st.duration_seconds,
                            timestamp=timestamp,
                        )
                    )
                    to_remove.append(tid)

        for tid in to_remove:
            st = self.active_tracks.pop(tid)
            self.archived_tracks[tid] = st
            while len(self.archived_tracks) > self.max_archived_tracks:
                self.archived_tracks.popitem(last=False)

        return visible, disappeared

    def get_track(self, track_id: int) -> TrackState | None:
        return self.active_tracks.get(track_id) or self.archived_tracks.get(track_id)

    def list_active(self, include_history: bool = False) -> list[dict[str, Any]]:
        return [t.to_dict(include_history=include_history) for t in self.active_tracks.values()]

    def reset(self) -> None:
        self.active_tracks.clear()
        self.archived_tracks.clear()
        self.seen_track_ids.clear()
        self._raw_to_display_id.clear()
        self._next_display_id = 1
