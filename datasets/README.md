# VisionTrack AI — Evaluation Datasets

Do not commit private videos or large public datasets to Git.

## Detection Evaluation (YOLO format)

To compute real `Precision`, `Recall`, `F1`, `mAP@50`, and `mAP@50-95`, provide a dataset YAML in `datasets/eval/<name>/data.yaml` pointing to labeled validation images and YOLO-format label `.txt` files, then run:

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_detection.py --data datasets/eval/<name>/data.yaml --weights models/weights/yolo11n.pt
```

## Tracking Evaluation (MOTChallenge format)

To compute real `IDF1`, `HOTA`, `MOTA`, `ID switches`, and `fragmentations`, provide a MOT-format ground-truth file (`gt.txt`) with columns `frame,id,bb_left,bb_top,bb_width,bb_height,conf,class,vis` plus the corresponding video sequence:

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_tracking.py --video datasets/eval/seq01/video.mp4 --gt datasets/eval/seq01/gt.txt --tracker bytetrack
.\.venv\Scripts\python.exe scripts/compare_trackers.py --video datasets/eval/seq01/video.mp4 --gt datasets/eval/seq01/gt.txt
```

If no ground-truth dataset is present, VisionTrack AI reports no dataset available rather than generating placeholder scores.
