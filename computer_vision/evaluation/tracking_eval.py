"""Pure NumPy/SciPy MOT tracking metrics: MOTA, IDF1, HOTA, ID switches, and fragmentations.

Computes genuine evaluation metrics against MOTChallenge-format ground truth
(frame,id,bb_left,bb_top,bb_width,bb_height,conf,class,vis).
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment


def compute_iou_matrix(gt_boxes: np.ndarray, pred_boxes: np.ndarray) -> np.ndarray:
    """Compute pairwise IoU between two arrays of [x1, y1, x2, y2] boxes."""
    if len(gt_boxes) == 0 or len(pred_boxes) == 0:
        return np.zeros((len(gt_boxes), len(pred_boxes)), dtype=np.float64)
    g = gt_boxes[:, None, :]
    p = pred_boxes[None, :, :]
    ix1 = np.maximum(g[..., 0], p[..., 0])
    iy1 = np.maximum(g[..., 1], p[..., 1])
    ix2 = np.minimum(g[..., 2], p[..., 2])
    iy2 = np.minimum(g[..., 3], p[..., 3])
    iw = np.maximum(0.0, ix2 - ix1)
    ih = np.maximum(0.0, iy2 - iy1)
    inter = iw * ih
    area_g = np.maximum(0.0, (g[..., 2] - g[..., 0])) * np.maximum(0.0, (g[..., 3] - g[..., 1]))
    area_p = np.maximum(0.0, (p[..., 2] - p[..., 0])) * np.maximum(0.0, (p[..., 3] - p[..., 1]))
    union = area_g + area_p - inter
    return np.where(union > 1e-9, inter / union, 0.0)


def load_mot_file(path: str | Path) -> dict[int, list[tuple[int, np.ndarray]]]:
    """Load MOTChallenge txt rows into {frame_idx: [(track_id, [x1,y1,x2,y2])]}."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"MOT file not found: {p}")
    frames: dict[int, list[tuple[int, np.ndarray]]] = defaultdict(list)
    with p.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [s.strip() for s in line.split(",")]
            if len(parts) < 6:
                continue
            frame_id = int(float(parts[0]))
            tid = int(float(parts[1]))
            x, y, w, h = map(float, parts[2:6])
            box = np.array([x, y, x + w, y + h], dtype=np.float64)
            frames[frame_id].append((tid, box))
    return dict(frames)


def evaluate_mot_sequences(
    gt_by_frame: dict[int, list[tuple[int, np.ndarray]]],
    pred_by_frame: dict[int, list[tuple[int, np.ndarray]]],
    *,
    iou_threshold: float = 0.5,
) -> dict[str, Any]:
    """Compute MOTA, ID switches, fragmentations, IDF1, and HOTA."""
    all_frames = sorted(set(gt_by_frame.keys()) | set(pred_by_frame.keys()))
    if not all_frames:
        return {
            "mota": 0.0,
            "idf1": 0.0,
            "hota": 0.0,
            "det_a": 0.0,
            "ass_a": 0.0,
            "id_switches": 0,
            "fragmentations": 0,
            "total_gt": 0,
            "total_pred": 0,
            "frames": 0,
        }

    # --- CLEAR MOT (MOTA, IDSW, Fragmentation) ---
    total_gt = 0
    total_pred = 0
    total_fp = 0
    total_fn = 0
    id_switches = 0
    fragmentations = 0
    last_match_for_gt: dict[int, int] = {}
    gt_was_tracked: dict[int, bool] = {}
    gt_currently_tracked: dict[int, bool] = {}

    for fid in all_frames:
        gt_items = gt_by_frame.get(fid, [])
        pr_items = pred_by_frame.get(fid, [])
        total_gt += len(gt_items)
        total_pred += len(pr_items)
        gt_ids = [x[0] for x in gt_items]
        pr_ids = [x[0] for x in pr_items]
        gt_boxes = np.array([x[1] for x in gt_items], dtype=np.float64) if gt_items else np.zeros((0, 4))
        pr_boxes = np.array([x[1] for x in pr_items], dtype=np.float64) if pr_items else np.zeros((0, 4))

        matched_gt: dict[int, int] = {}
        matched_pr: set[int] = set()
        if len(gt_items) > 0 and len(pr_items) > 0:
            iou = compute_iou_matrix(gt_boxes, pr_boxes)
            cost = 1.0 - iou
            rows, cols = linear_sum_assignment(cost)
            for r, c in zip(rows, cols):
                if iou[r, c] >= iou_threshold:
                    gid, pid = gt_ids[r], pr_ids[c]
                    matched_gt[gid] = pid
                    matched_pr.add(pid)
                    if gid in last_match_for_gt and last_match_for_gt[gid] != pid:
                        id_switches += 1
                    last_match_for_gt[gid] = pid

        total_fn += len(gt_items) - len(matched_gt)
        total_fp += len(pr_items) - len(matched_pr)

        for gid in gt_ids:
            now_tracked = gid in matched_gt
            prev_tracked = gt_currently_tracked.get(gid, False)
            if now_tracked and not prev_tracked and gt_was_tracked.get(gid, False):
                fragmentations += 1
            if now_tracked:
                gt_was_tracked[gid] = True
            gt_currently_tracked[gid] = now_tracked

    mota = (1.0 - (total_fn + total_fp + id_switches) / total_gt) if total_gt > 0 else 0.0

    # --- IDF1 (global optimal bipartite matching over ID co-occurrences) ---
    gt_unique = sorted({gid for items in gt_by_frame.values() for gid, _ in items})
    pr_unique = sorted({pid for items in pred_by_frame.values() for pid, _ in items})
    gt_idx_map = {gid: i for i, gid in enumerate(gt_unique)}
    pr_idx_map = {pid: j for j, pid in enumerate(pr_unique)}
    id_tp_mat = np.zeros((len(gt_unique), len(pr_unique)), dtype=np.float64)

    for fid in all_frames:
        gt_items = gt_by_frame.get(fid, [])
        pr_items = pred_by_frame.get(fid, [])
        if not gt_items or not pr_items:
            continue
        gt_boxes = np.array([x[1] for x in gt_items], dtype=np.float64)
        pr_boxes = np.array([x[1] for x in pr_items], dtype=np.float64)
        iou = compute_iou_matrix(gt_boxes, pr_boxes)
        rows, cols = linear_sum_assignment(1.0 - iou)
        for r, c in zip(rows, cols):
            if iou[r, c] >= iou_threshold:
                id_tp_mat[gt_idx_map[gt_items[r][0]], pr_idx_map[pr_items[c][0]]] += 1.0

    idtp = 0.0
    if id_tp_mat.size > 0:
        rows, cols = linear_sum_assignment(-id_tp_mat)
        idtp = float(id_tp_mat[rows, cols].sum())
    denom = total_gt + total_pred
    idf1 = (2.0 * idtp / denom) if denom > 0 else 0.0

    # --- HOTA averaged over alpha in {0.05, 0.10, ..., 0.95} ---
    alphas = np.linspace(0.05, 0.95, 19)
    hota_vals: list[float] = []
    deta_vals: list[float] = []
    assa_vals: list[float] = []

    if total_gt > 0 and total_pred > 0:
        for alpha in alphas:
            tpa = 0.0
            fna = 0.0
            fpa = 0.0
            pair_matches: dict[tuple[int, int], int] = defaultdict(int)
            gt_matches_count: dict[int, int] = defaultdict(int)
            pr_matches_count: dict[int, int] = defaultdict(int)
            for fid in all_frames:
                gt_items = gt_by_frame.get(fid, [])
                pr_items = pred_by_frame.get(fid, [])
                if not gt_items:
                    fpa += len(pr_items)
                    continue
                if not pr_items:
                    fna += len(gt_items)
                    continue
                gt_boxes = np.array([x[1] for x in gt_items], dtype=np.float64)
                pr_boxes = np.array([x[1] for x in pr_items], dtype=np.float64)
                iou = compute_iou_matrix(gt_boxes, pr_boxes)
                rows, cols = linear_sum_assignment(1.0 - iou)
                matched = 0
                for r, c in zip(rows, cols):
                    if iou[r, c] >= alpha:
                        matched += 1
                        gid, pid = gt_items[r][0], pr_items[c][0]
                        pair_matches[(gid, pid)] += 1
                        gt_matches_count[gid] += 1
                        pr_matches_count[pid] += 1
                tpa += matched
                fna += len(gt_items) - matched
                fpa += len(pr_items) - matched
            det_a = tpa / (tpa + fna + fpa) if (tpa + fna + fpa) > 0 else 0.0
            if tpa > 0:
                ass_sum = 0.0
                for (gid, pid), tp_pair in pair_matches.items():
                    fpa_pair = pr_matches_count[pid] - tp_pair
                    fna_pair = gt_matches_count[gid] - tp_pair
                    ass_sum += tp_pair * (tp_pair / (tp_pair + fpa_pair + fna_pair))
                ass_a = ass_sum / tpa
            else:
                ass_a = 0.0
            deta_vals.append(det_a)
            assa_vals.append(ass_a)
            hota_vals.append(float(np.sqrt(max(0.0, det_a * ass_a))))
        hota = float(np.mean(hota_vals))
        mean_deta = float(np.mean(deta_vals))
        mean_assa = float(np.mean(assa_vals))
    else:
        hota = mean_deta = mean_assa = 0.0

    return {
        "mota": round(mota, 4),
        "idf1": round(idf1, 4),
        "hota": round(hota, 4),
        "det_a": round(mean_deta, 4),
        "ass_a": round(mean_assa, 4),
        "id_switches": int(id_switches),
        "fragmentations": int(fragmentations),
        "total_gt": int(total_gt),
        "total_pred": int(total_pred),
        "frames": len(all_frames),
        "iou_threshold": iou_threshold,
    }
