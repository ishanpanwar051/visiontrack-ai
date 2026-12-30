# VisionTrack AI — Models

Do not commit large model weight files (`*.pt`, `*.onnx`, `*.engine`) to Git.

## Supported Pretrained Weights

Place weights in `models/weights/`:

- `yolo11n.pt` (default lightweight model — recommended for 4 GB VRAM / 8 GB RAM or CPU)
- `yolov8n.pt` (lightweight baseline)
- `yolo11s.pt` (higher accuracy, slower on CPU)

When `yolo11n.pt` is missing, VisionTrack AI attempts to download it into `models/weights/` on first startup using Ultralytics (requires internet access). For offline environments, place the weight file manually into `models/weights/` and set `MODEL_WEIGHTS` in `.env`.

## Notes

- All detection models here are **pretrained COCO checkpoints** (no custom training or fine-tuning is claimed).
- The 15 monitored COCO classes exposed in the UI are: `person`, `car`, `motorcycle`, `bicycle`, `bus`, `truck`, `train`, `traffic light`, `dog`, `cat`, `chair`, `backpack`, `bottle`, `laptop`, `cell phone` (`Mobile phone`).
