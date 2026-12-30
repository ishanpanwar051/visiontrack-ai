"""CLI: Evaluate ByteTrack or BoT-SORT against a real MOTChallenge gt.txt file."""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from computer_vision.detection.detector import ObjectDetector
from computer_vision.evaluation.compare import save_report
from computer_vision.evaluation.tracking_eval import evaluate_mot_sequences, load_mot_file
from computer_vision.tracking.tracker import create_tracker


def run_tracker_on_video(
    detector: ObjectDetector,
    video_path: Path,
    tracker_name: str,
    *,
    max_frames: int | None = None,
) -> dict[int, list[tuple[int, np.ndarray]]]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video: {video_path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    tracker = create_tracker(tracker_name, fps=fps)
    preds: dict[int, list[tuple[int, np.ndarray]]] = defaultdict(list)
    idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            idx += 1
            det_res = detector.predict(frame)
            obs = tracker.update(det_res, frame)
            for o in obs:
                preds[idx].append((int(o["track_id"]), np.array(o["bbox"], dtype=np.float64)))
            if max_frames and idx >= max_frames:
                break
    finally:
        cap.release()
    return dict(preds)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate multi-object tracking metrics (MOTA, IDF1, HOTA).")
    parser.add_argument("--video", required=True)
    parser.add_argument("--gt", required=True, help="Path to MOTChallenge gt.txt.")
    parser.add_argument("--weights", default="models/weights/yolo11n.pt")
    parser.add_argument("--tracker", choices=["bytetrack", "botsort"], default="bytetrack")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--max-frames", type=int, default=None)
    parser.add_argument("--out-dir", default="reports/generated")
    args = parser.parse_args()

    gt = load_mot_file(args.gt)
    det = ObjectDetector(weights_path=args.weights, device=args.device)
    det.load()
    preds = run_tracker_on_video(det, Path(args.video), args.tracker, max_frames=args.max_frames)
    metrics = evaluate_mot_sequences(gt, preds)
    report = {
        "title": f"Tracking Evaluation ({args.tracker})",
        "tracker": args.tracker,
        "weights": args.weights,
        "video": args.video,
        "gt": args.gt,
        **metrics,
    }
    jp, mp = save_report(report, args.out_dir, f"tracking_eval_{args.tracker}")
    print(metrics)
    print(f"Saved: {jp}\nSaved: {mp}")


if __name__ == "__main__":
    main()
