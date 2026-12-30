"""Unit tests for trajectory math, TrackManager lifecycle, and ByteTrack/BoT-SORT adapters."""

from __future__ import annotations

import numpy as np

from computer_vision.detection.detector import Detection, DetectionResult
from computer_vision.tracking.track_manager import TrackManager
from computer_vision.tracking.tracker import create_tracker
from computer_vision.tracking.trajectory import angle_to_compass, angular_difference_deg


def test_compass_and_angular_difference() -> None:
    assert angle_to_compass(20, 0) == "E"
    assert angle_to_compass(0, 20) == "S"
    assert angle_to_compass(-20, 0) == "W"
    assert angle_to_compass(0, -20) == "N"
    assert angle_to_compass(1, 1) == "stationary"
    assert angular_difference_deg(350, 10) == 20.0
    assert angular_difference_deg(0, 180) == 180.0


def test_track_manager_dedup_stationary_and_disappearance() -> None:
    mgr = TrackManager(max_history=5, max_lost_frames=2, stationary_epsilon_px=10.0, stationary_seconds=2.0)
    obs = [
        {"track_id": 1, "class_name": "person", "class_id": 0, "bbox": (10, 10, 30, 60), "confidence": 0.9},
        # Duplicate ID in same frame must be deduplicated
        {"track_id": 1, "class_name": "person", "class_id": 0, "bbox": (12, 10, 32, 60), "confidence": 0.8},
    ]
    vis, disp = mgr.update(obs, 0.0)
    assert len(vis) == 1 and disp == []

    # Remain stationary for 2.5 seconds
    for t in (0.5, 1.0, 1.5, 2.0, 2.5):
        mgr.update(obs[:1], t)
    tr = mgr.get_track(1)
    assert tr is not None
    assert tr.is_stationary
    assert len(tr.history) == 5  # Bounded deque enforced

    # Lost for 3 frames -> disappears and archives
    assert mgr.update([], 3.0)[1] == []
    assert mgr.update([], 3.5)[1] == []
    _, gone = mgr.update([], 4.0)
    assert len(gone) == 1 and gone[0].track_id == 1
    assert mgr.get_track(1) is not None
    assert not mgr.get_track(1).active


def test_bytetrack_and_botsort_persistent_ids() -> None:
    frame = np.zeros((360, 640, 3), dtype=np.uint8)
    for name in ("bytetrack", "botsort"):
        tracker = create_tracker(name, fps=25.0)
        ids_seen = []
        for step in range(5):
            x = 100 + step * 8
            det = DetectionResult(
                detections=[Detection(bbox=(x, 100, x + 50, 200), confidence=0.88, class_id=0, class_name="person")],
                inference_ms=5.0,
                device="cpu",
                frame_shape=(360, 640),
            )
            obs = tracker.update(det, frame)
            assert len(obs) == 1, f"{name} lost object at step {step}"
            ids_seen.append(obs[0]["track_id"])
        assert len(set(ids_seen)) == 1, f"{name} switched IDs unexpectedly: {ids_seen}"
        tracker.reset()


def test_sequential_gap_free_display_ids_and_low_conf_tracking() -> None:
    mgr = TrackManager()
    # Raw tracker IDs jump (1, 7, 19) due to discarded unconfirmed tracklets -> display IDs must be 1, 2, 3
    obs = [
        {"track_id": 1, "class_name": "person", "class_id": 0, "bbox": (10, 10, 30, 60), "confidence": 0.9},
        {"track_id": 7, "class_name": "car", "class_id": 2, "bbox": (100, 10, 180, 70), "confidence": 0.8},
        {"track_id": 19, "class_name": "bicycle", "class_id": 1, "bbox": (220, 20, 260, 70), "confidence": 0.35},
    ]
    vis, _ = mgr.update(obs, 0.0)
    assert [t.track_id for t in vis] == [1, 2, 3]
    # Re-observing same raw IDs preserves exact sequential IDs
    vis2, _ = mgr.update([obs[2], obs[0]], 0.1)
    assert sorted(t.track_id for t in vis2) == [1, 3]
    mgr.reset()
    vis3, _ = mgr.update([obs[1]], 0.2)
    assert vis3[0].track_id == 1

    # Low/mid confidence (0.32) must be tracked when tracker is configured for confidence=0.25
    frame = np.zeros((360, 640, 3), dtype=np.uint8)
    tracker = create_tracker("bytetrack", fps=25.0, confidence=0.25)
    for step in range(4):
        x = 120 + step * 5
        det = DetectionResult(
            detections=[Detection(bbox=(x, 80, x + 40, 140), confidence=0.32, class_id=1, class_name="bicycle")],
            inference_ms=4.0,
            device="cpu",
            frame_shape=(360, 640),
        )
        out = tracker.update(det, frame)
    assert len(out) == 1 and out[0]["class_name"] == "bicycle"
    tracker.update_thresholds(0.40)
    assert tracker._args.track_high_thresh == 0.40
