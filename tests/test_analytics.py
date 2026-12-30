"""Unit tests for counting, line crossing, zone intrusion, wrong direction, speed, and crowd."""

from __future__ import annotations

import pytest

from computer_vision.analytics.counting import LineCrossingCounter
from computer_vision.analytics.crowd import CrowdAnalyzer, classify_density
from computer_vision.analytics.movement import HeatmapAccumulator
from computer_vision.analytics.speed import SpeedEstimator
from computer_vision.analytics.zones import ZoneMonitor
from computer_vision.calibration.calibrator import UNCALIBRATED_MESSAGE, CameraCalibration
from computer_vision.tracking.trajectory import TrackState


def _make_track(tid: int, cls_name: str, foot_xy: tuple[float, float], ts: float) -> TrackState:
    fx, fy = foot_xy
    return TrackState(
        track_id=tid,
        class_name=cls_name,
        class_id=0 if cls_name == "person" else 2,
        bbox=(fx - 10, fy - 40, fx + 10, fy),
        confidence=0.9,
        first_seen_ts=ts,
        last_seen_ts=ts,
    )


def _move(tr: TrackState, foot_xy: tuple[float, float], ts: float) -> None:
    fx, fy = foot_xy
    tr.update((fx - 10, fy - 40, fx + 10, fy), 0.9, ts)


def test_line_crossing_entry_exit_no_double_count() -> None:
    line = {
        "id": 1,
        "zone_name": "Main Gate",
        "zone_type": "counting_line",
        "coord_space": "normalized",
        "polygon_coordinates": [[0.0, 0.5], [1.0, 0.5]],
        "config": {"active": True, "monitored_classes": ["person", "car"]},
    }
    counter = LineCrossingCounter([line])
    shape = (400, 600)  # horizontal line at y=200

    p = _make_track(10, "person", (300, 150), 0.0)
    counter.update([p], shape, 0.0)

    # Cross from y=150 (negative side) to y=260 (positive side) -> entry
    _move(p, (300, 260), 0.5)
    ev1 = counter.update([p], shape, 0.5)
    assert len(ev1) == 1 and ev1[0].direction == "entry"

    # Jitter near line should NOT double count
    _move(p, (300, 201), 0.6)
    assert counter.update([p], shape, 0.6) == []
    _move(p, (300, 270), 0.7)
    assert counter.update([p], shape, 0.7) == []

    # Cross back -> exit
    _move(p, (300, 120), 1.5)
    ev2 = counter.update([p], shape, 1.5)
    assert len(ev2) == 1 and ev2[0].direction == "exit"

    # Second entry with same ID is ignored (already counted in entry direction)
    _move(p, (300, 280), 2.5)
    assert counter.update([p], shape, 2.5) == []

    summary = counter.summary()
    assert summary["total_objects"] == 1
    assert summary["total_entry"] == 1
    assert summary["total_exit"] == 1

    # Class filter respected
    dog = _make_track(11, "dog", (300, 100), 3.0)
    counter.update([dog], shape, 3.0)
    _move(dog, (300, 300), 3.5)
    assert counter.update([dog], shape, 3.5) == []

    counter.reset()
    assert counter.summary()["total_objects"] == 0


def test_zone_intrusion_deduplicated_and_exit() -> None:
    zone = {
        "id": 7,
        "zone_name": "Restricted Bay",
        "zone_type": "restricted",
        "coord_space": "pixel",
        "polygon_coordinates": [[100, 100], [300, 100], [300, 300], [100, 300]],
        "config": {"active": True, "monitored_classes": ["person"]},
    }
    mon = ZoneMonitor([zone])
    p = _make_track(1, "person", (50, 200), 0.0)
    assert mon.update([p], (400, 600), 0.0) == []

    _move(p, (150, 200), 0.5)
    ev = mon.update([p], (400, 600), 0.5)
    assert [e.event_type for e in ev] == ["zone_entry"]
    assert 7 in mon.intruded_zone_ids

    # Staying inside does NOT duplicate alert
    _move(p, (200, 220), 1.0)
    assert mon.update([p], (400, 600), 1.0) == []

    # Exit emits zone_exit
    _move(p, (350, 200), 2.0)
    ev_out = mon.update([p], (400, 600), 2.0)
    assert [e.event_type for e in ev_out] == ["zone_exit"]
    assert 7 not in mon.intruded_zone_ids


def test_wrong_direction_detection() -> None:
    lane = {
        "id": 9,
        "zone_name": "Eastbound Lane",
        "zone_type": "direction",
        "coord_space": "pixel",
        "polygon_coordinates": [[0, 0], [600, 0], [600, 400], [0, 400]],
        "config": {"active": True, "allowed_direction_deg": 0.0, "angle_tolerance_deg": 60.0},
    }
    mon = ZoneMonitor([lane])
    car = _make_track(5, "car", (500, 200), 0.0)
    for i in range(1, 7):
        _move(car, (500 - i * 15, 200), i * 0.2)
    events = mon.update([car], (400, 600), 1.2)
    assert any(e.event_type == "wrong_direction" for e in events)


def test_speed_estimator_uncalibrated_and_calibrated_math() -> None:
    uncal = SpeedEstimator(CameraCalibration())
    assert uncal.status_message == UNCALIBRATED_MESSAGE
    car = _make_track(1, "car", (0, 100), 0.0)
    _move(car, (100, 100), 1.0)
    assert uncal.update([car], (400, 600), 1.0) == []
    assert car.speed_kmh is None

    # 100 pixels = 10 meters -> moving 100 px in 1.0 s = 10 m/s = 36.0 km/h
    cal = CameraCalibration(
        mode="reference_line",
        reference_points=[(0.0, 0.0), (100.0, 0.0)],
        distance_meters=10.0,
        speed_limit_kmh=30.0,
    )
    assert cal.is_calibrated
    est = SpeedEstimator(cal, min_dt_seconds=0.2)
    ev = est.update([car], (400, 600), 1.0)
    assert car.speed_kmh == pytest.approx(36.0, abs=0.5)
    assert len(ev) == 1 and ev[0].track_id == 1

    # Homography exact identity check: 1 px = 0.5 m
    hcal = CameraCalibration(
        mode="homography",
        reference_points=[(0, 0), (100, 0), (100, 100), (0, 100)],
        world_points=[(0, 0), (50, 0), (50, 50), (0, 50)],
        speed_limit_kmh=80.0,
    )
    assert hcal.distance_in_meters((0, 0), (20, 0)) == pytest.approx(10.0, abs=1e-4)


def test_crowd_density_thresholds_and_heatmap() -> None:
    assert classify_density(3, low_max=5, medium_max=15, high_max=30) == "Low"
    assert classify_density(10, low_max=5, medium_max=15, high_max=30) == "Medium"
    assert classify_density(20, low_max=5, medium_max=15, high_max=30) == "High"
    assert classify_density(40, low_max=5, medium_max=15, high_max=30) == "Critical"

    analyzer = CrowdAnalyzer(low_max=1, medium_max=2, high_max=3)
    people = [_make_track(i, "person", (50 + i * 20, 100), 0.0) for i in range(4)]
    alerts = analyzer.update(people, {}, {}, 10.0)
    assert analyzer.current_level == "Critical"
    assert len(alerts) == 1 and alerts[0].level == "Critical"

    hm = HeatmapAccumulator()
    hm.update(people, (200, 300))
    png = hm.encode_png((300, 200))
    assert png is not None and png[:8] == b"\x89PNG\r\n\x1a\n"
