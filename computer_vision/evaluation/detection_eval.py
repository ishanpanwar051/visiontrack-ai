"""Real YOLO detection evaluation and hardware latency/FPS benchmarking."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np

from computer_vision.detection.detector import ObjectDetector


def benchmark_detector(
    detector: ObjectDetector,
    frames: list[np.ndarray],
    *,
    warmup: int = 3,
) -> dict[str, Any]:
    """Measure genuine inference latency (mean/p50/p95 ms) and FPS on provided frames."""
    if not frames:
        raise ValueError("At least one frame is required for benchmarking.")
    for i in range(min(warmup, len(frames))):
        detector.predict(frames[i % len(frames)])

    latencies_ms: list[float] = []
    total_detections = 0
    t_start = time.perf_counter()
    for frame in frames:
        res = detector.predict(frame)
        latencies_ms.append(res.inference_ms)
        total_detections += len(res.detections)
    elapsed_s = max(1e-6, time.perf_counter() - t_start)

    arr = np.array(latencies_ms, dtype=np.float64)
    return {
        "model_name": detector.weights_path.name,
        "device": detector.device,
        "image_size": detector.imgsz,
        "frames_benchmarked": len(frames),
        "total_detections": total_detections,
        "mean_inference_ms": round(float(arr.mean()), 2),
        "p50_inference_ms": round(float(np.percentile(arr, 50)), 2),
        "p95_inference_ms": round(float(np.percentile(arr, 95)), 2),
        "measured_fps": round(float(len(frames) / elapsed_s), 2),
    }


def evaluate_yolo_dataset(
    weights_path: str | Path,
    dataset_yaml: str | Path,
    *,
    imgsz: int = 640,
    device: str = "auto",
) -> dict[str, Any]:
    """Run Ultralytics model.val() on a labeled YOLO dataset YAML (no fake metrics)."""
    data_path = Path(dataset_yaml)
    if not data_path.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_path}")
    w_path = Path(weights_path)
    if not w_path.is_file():
        raise FileNotFoundError(f"Model weights not found: {w_path}")

    from ultralytics import YOLO

    from computer_vision.detection.detector import resolve_device

    dev = resolve_device(device)
    model = YOLO(str(w_path))
    t0 = time.perf_counter()
    metrics = model.val(data=str(data_path), imgsz=imgsz, device=dev, verbose=False)
    elapsed_s = time.perf_counter() - t0

    precision = float(metrics.box.mp)
    recall = float(metrics.box.mr)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 1e-9 else 0.0
    speed = metrics.speed or {}
    infer_ms = float(speed.get("inference", 0.0))

    return {
        "weights_path": str(w_path),
        "dataset_yaml": str(data_path),
        "device": dev,
        "image_size": imgsz,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "map50": round(float(metrics.box.map50), 4),
        "map50_95": round(float(metrics.box.map), 4),
        "inference_ms": round(infer_ms, 2),
        "fps": round(1000.0 / infer_ms, 2) if infer_ms > 0 else 0.0,
        "total_eval_seconds": round(elapsed_s, 2),
    }
