"""CLI: Side-by-side comparison of ByteTrack vs. BoT-SORT on real MOT ground truth."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from computer_vision.detection.detector import ObjectDetector
from computer_vision.evaluation.compare import save_report
from computer_vision.evaluation.tracking_eval import evaluate_mot_sequences, load_mot_file
from scripts.evaluate_tracking import run_tracker_on_video


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare ByteTrack vs. BoT-SORT on a MOT sequence.")
    parser.add_argument("--video", required=True)
    parser.add_argument("--gt", required=True)
    parser.add_argument("--weights", default="models/weights/yolo11n.pt")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--max-frames", type=int, default=None)
    parser.add_argument("--out-dir", default="reports/generated")
    args = parser.parse_args()

    gt = load_mot_file(args.gt)
    det = ObjectDetector(weights_path=args.weights, device=args.device)
    det.load()

    rows = []
    for tname in ("bytetrack", "botsort"):
        t0 = time.perf_counter()
        preds = run_tracker_on_video(det, Path(args.video), tname, max_frames=args.max_frames)
        elapsed = time.perf_counter() - t0
        m = evaluate_mot_sequences(gt, preds)
        rows.append(
            {
                "tracker": tname,
                "mota": m["mota"],
                "idf1": m["idf1"],
                "hota": m["hota"],
                "id_switches": m["id_switches"],
                "fragmentations": m["fragmentations"],
                "runtime_s": round(elapsed, 2),
            }
        )

    jp, mp = save_report(
        {"title": "ByteTrack vs BoT-SORT Comparison", "video": args.video, "gt": args.gt, "rows": rows},
        args.out_dir,
        "tracker_comparison",
    )
    print(rows)
    print(f"Saved: {jp}\nSaved: {mp}")


if __name__ == "__main__":
    main()
