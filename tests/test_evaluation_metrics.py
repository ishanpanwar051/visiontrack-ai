"""Unit tests for genuine MOT evaluation metrics (MOTA, IDF1, HOTA, IDSW, fragmentation)."""

from __future__ import annotations

import numpy as np
import pytest

from computer_vision.evaluation.tracking_eval import evaluate_mot_sequences


def test_perfect_tracking_scores_one() -> None:
    gt = {
        1: [(1, np.array([10, 10, 50, 50], dtype=float)), (2, np.array([100, 10, 140, 50], dtype=float))],
        2: [(1, np.array([12, 10, 52, 50], dtype=float)), (2, np.array([102, 10, 142, 50], dtype=float))],
        3: [(1, np.array([14, 10, 54, 50], dtype=float)), (2, np.array([104, 10, 144, 50], dtype=float))],
    }
    res = evaluate_mot_sequences(gt, gt)
    assert res["mota"] == pytest.approx(1.0)
    assert res["idf1"] == pytest.approx(1.0)
    assert res["hota"] == pytest.approx(1.0)
    assert res["id_switches"] == 0
    assert res["fragmentations"] == 0


def test_id_switch_and_fragmentation_detected() -> None:
    box = np.array([10, 10, 60, 60], dtype=float)
    gt = {
        1: [(1, box)],
        2: [(1, box)],
        3: [(1, box)],
        4: [(1, box)],
    }
    # Dropped on frame 2 (causes fragmentation when re-acquired on frame 3) and ID switches 10 -> 20
    pred = {
        1: [(10, box)],
        3: [(20, box)],
        4: [(20, box)],
    }
    res = evaluate_mot_sequences(gt, pred)
    assert res["id_switches"] == 1
    assert res["fragmentations"] == 1
    assert res["mota"] == pytest.approx(1.0 - (1 + 0 + 1) / 4.0)
    assert res["idf1"] == pytest.approx((2.0 * 2.0) / (4.0 + 3.0), abs=1e-3)
    assert 0.0 < res["hota"] < 1.0


def test_empty_sequences_safe() -> None:
    res = evaluate_mot_sequences({}, {})
    assert res["mota"] == 0.0
    assert res["hota"] == 0.0
    assert res["frames"] == 0
