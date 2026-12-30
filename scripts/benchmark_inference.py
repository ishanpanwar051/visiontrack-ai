"""CLI: Benchmark real YOLO inference latency and FPS on current hardware."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from computer_vision.detection.detector import ObjectDetector
from computer_vision.evaluation.compare import save_report
from computer_vision.evaluation.detection_eval import benchmark_detector


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark YOLO inference speed.")
    parser.add_argument("--weights", default="models/weights/yolo11n.pt")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--frames", type=int, default=30)
    parser.add_argument("--video", default=None, help="Optional video file to sample frames from.")
    parser.add_argument("--out-dir", default="reports/generated")
    args = parser.parse_args()

    frames: list[np.ndarray] = []
    if args.video:
        cap = cv2.VideoCapture(args.video)
        while len(frames) < args.frames and cap.isOpened():
            ok, f = cap.read()
            if not ok:
                break
            frames.append(f)
        cap.release()
    if not frames:
        rng = np.random.default_rng(42)
        frames = [rng.integers(0, 255, (360, 640, 3), dtype=np.uint8) for _ in range(args.frames)]

    det = ObjectDetector(weights_path=args.weights, imgsz=args.imgsz, device=args.device)
    det.load()
    res = benchmark_detector(det, frames, warmup=5)
    jp, mp = save_report({"title": f"Inference Benchmark ({det.weights_path.name})", **res}, args.out_dir, "benchmark")
    print(res)
    print(f"Saved: {jp}\nSaved: {mp}")


if __name__ == "__main__":
    main()
