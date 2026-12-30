"""CLI: Evaluate YOLO detection against a real labeled YOLO dataset YAML."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from computer_vision.evaluation.compare import save_report
from computer_vision.evaluation.detection_eval import evaluate_yolo_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate YOLO object detection metrics.")
    parser.add_argument("--data", required=True, help="Path to YOLO dataset YAML.")
    parser.add_argument("--weights", default="models/weights/yolo11n.pt")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--out-dir", default="reports/generated")
    args = parser.parse_args()

    res = evaluate_yolo_dataset(args.weights, args.data, imgsz=args.imgsz, device=args.device)
    jp, mp = save_report({"title": f"Detection Evaluation ({Path(args.weights).name})", **res}, args.out_dir, "detection_eval")
    print(res)
    print(f"Saved: {jp}\nSaved: {mp}")


if __name__ == "__main__":
    main()
